"""Line-by-line Python port of the register / stack-offset allocator of category-labs/monad @ 2690448babbf

  category/vm/compiler/ir/x86/virtual_stack.cpp   (Stack, StackElem: every function the emitter uses)
  category/vm/compiler/ir/x86/emitter.cpp          (allocator-facing emitter functions, cited by line)

plus a machine that records, for every physical location (3 Gpq256 register groups, 16 ymm registers, EVM stack
slots [rbp + 32*k]), the abstract value tag it holds.  Every emitted move / write / clobber updates the machine.

check() asserts at any point:
  (1) every recorded location (gpr, avx, stack offset; a literal needs no location) of every live element holds
      that element's tag;
  (2) no two live elements own the same register or stack offset; ownership maps, free queues and the
      available-offset set agree.
Faults for negative controls are switched on by name in Stack.faults.
"""
import heapq
import itertools

GENERAL_REG_COUNT = 3
AVX_REG_COUNT = 16
VOLATILE_GENERAL_REG = 2          # emitter.cpp: volatile_general_reg == rdi_general_reg (group rcx,rsi,rdx,rdi)
CALLEE_SAVE_GENERAL_REG = 0       # virtual_stack.cpp:656

_tag = itertools.count(1)


def fresh():
    return next(_tag)


class Violation(Exception):
    pass


class Elem:
    """StackElem (virtual_stack.hpp:173)"""
    _ids = itertools.count(1)

    def __init__(self, stack):
        self.stack = stack
        self.id = next(Elem._ids)
        self.indices = set()            # stack_indices_
        self.lit = None                 # literal_ (int)
        self.so = None                  # stack_offset_ : (offset, prevloc)
        self.g = None                   # general_reg_
        self.a = None                   # avx_reg_
        self.rg = 0                     # reserve_general_reg_count_
        self.ra = 0                     # reserve_avx_reg_count_
        self.refs = 0
        self.tag = fresh()
        self.pending = False            # allocated register not yet written by the op
        self.touched = 0                # touched_memory_size_
        self.destroyed = False
        stack.alive[self.id] = self

    def __repr__(self):
        p = []
        if self.lit is not None:
            p.append("lit=%x" % self.lit)
        if self.so is not None:
            p.append("so=%d/%s" % self.so)
        if self.g is not None:
            p.append("g=%d" % self.g)
        if self.a is not None:
            p.append("a=%d" % self.a)
        return "E%d[%s]{%s}" % (self.id, ",".join(map(str, sorted(self.indices))), " ".join(p))

    # virtual_stack.cpp:97
    def preferred_stack_offset(self):
        return self.stack.min_delta if not self.indices else min(self.indices)

    def is_on_stack(self):
        return bool(self.indices)

    # 156
    def insert_stack_offset(self, off):
        S = self.stack
        assert self.so is None, "insert_stack_offset: has offset"
        self.so = off
        if off[0] not in S.available:
            S.flag("assert: insert_stack_offset: offset %d not available (MONAD_ASSERT removed==1)" % off[0])
        S.available.discard(off[0])

    # 164
    def insert_avx_reg(self):
        S = self.stack
        assert self.a is None
        x = heapq.heappop(S.free_avx)
        self.a = x
        assert S.avx_elems[x] is None, "insert_avx_reg: slot owned"
        S.avx_elems[x] = self

    # 174
    def insert_general_reg(self):
        S = self.stack
        r = heapq.heappop(S.free_gen)
        assert self.g is None
        assert S.gen_elems[r] is None, "insert_general_reg: slot owned"
        self.g = r
        S.gen_elems[r] = self

    # 184..226
    def free_avx_reg(self):
        S = self.stack
        heapq.heappush(S.free_avx, self.a)
        assert S.avx_elems[self.a] is self
        S.avx_elems[self.a] = None

    def free_general_reg(self):
        S = self.stack
        heapq.heappush(S.free_gen, self.g)
        assert S.gen_elems[self.g] is self
        S.gen_elems[self.g] = None

    def free_stack_offset(self):
        S = self.stack
        if self.so[0] in S.available:
            S.flag("assert: free_stack_offset: %d already available (MONAD_ASSERT inserted)" % self.so[0])
        S.available.add(self.so[0])

    def remove_avx_reg(self):
        self.free_avx_reg()
        self.a = None

    def remove_general_reg(self):
        self.free_general_reg()
        self.g = None

    def remove_stack_offset(self):
        self.free_stack_offset()
        self.so = None

    # 233 ~StackElem
    def destroy(self):
        S = self.stack
        if self.so is not None:
            self.free_stack_offset()
        if self.a is not None:
            self.free_avx_reg()
        if self.g is not None:
            self.free_general_reg()
        if S.dc_e is self:
            S.dc_e = None
        if S.dc_ne is self:
            S.dc_ne = None
        self.destroyed = True
        S.alive.pop(self.id, None)


class Machine:
    """physical state: value tag per location"""

    def __init__(self):
        self.g = [("garbage", 0)] * GENERAL_REG_COUNT
        self.a = [("garbage", 0)] * AVX_REG_COUNT
        self.mem = {}
        self.writes = 0

    def copy(self):
        m = Machine()
        m.g, m.a, m.mem = list(self.g), list(self.a), dict(self.mem)
        return m


class Stack:
    """virtual_stack.cpp Stack, plus the emitter-side helpers that emit moves (emitter.cpp lines cited)."""

    def __init__(self, faults=()):
        self.faults = set(faults)
        self.alive = {}
        self.leaks = 0
        self.cov = {}
        self.M = Machine()
        self.violations = []
        self.where = None
        self.reset_state()

    def reset_state(self):
        self.slots = {}
        self.dc_e = self.dc_ne = None
        self.dc_comp = None
        self.gen_elems = [None] * GENERAL_REG_COUNT
        self.avx_elems = [None] * AVX_REG_COUNT
        self.free_gen = list(range(GENERAL_REG_COUNT))
        self.free_avx = list(range(AVX_REG_COUNT))
        heapq.heapify(self.free_gen)
        heapq.heapify(self.free_avx)
        self.available = set()
        self.top = -1
        self.min_delta = self.delta = self.max_delta = 0
        self.did_min_dec = self.did_max_inc = False

    # ------------------------------------------------------------------ refcounting (StackElemRef)
    def new_elem(self):
        e = Elem(self)
        e.refs = 1
        return e

    def drop(self, e):
        if e is None:
            return
        e.refs -= 1
        assert e.refs >= 0
        if e.refs == 0:
            e.destroy()

    def hold(self, e):
        e.refs += 1
        return e

    def _set_slot(self, i, e):
        old = self.slots.get(i)
        self.slots[i] = e          # takes over the caller's reference
        if old is not None:
            self.drop(old)

    # ------------------------------------------------------------------ blocks (281, 317)
    def begin_new_block(self, mn, d, mx):
        for i in list(self.slots):
            e = self.slots.pop(i)
            self.drop(e)
        for e in list(self.alive.values()):
            self.leaks += 1
            e.destroyed = True
        self.alive.clear()
        self.reset_state()
        self.M = Machine()
        for i in range(-1, mn - 1, -1):
            e = self.new_elem()
            e.so = (i, "Unknown")
            e.indices.add(i)
            e.tag = ("in", i)
            self.M.mem[i] = e.tag
            self.slots[i] = e
        for i in range(0, mx):
            self.available.add(i)
        self.did_min_dec = mn < 0
        self.did_max_inc = mx > 0
        self.min_delta, self.delta, self.max_delta = mn, d, mx

    def continue_block(self, pmn, pd, pmx):
        nmn = min(self.delta + pmn, self.min_delta)
        nd = self.delta + pd
        nmx = max(self.delta + pmx, self.max_delta)
        for i in range(self.min_delta - 1, nmn - 1, -1):
            e = self.new_elem()
            e.so = (i, "Unknown")
            e.indices.add(i)
            e.tag = ("in", i)
            self.M.mem[i] = e.tag
            self.slots[i] = e
        for i in range(self.max_delta, nmx):
            self.available.add(i)
        self.did_min_dec = nmn < self.min_delta
        self.did_max_inc = nmx > self.max_delta
        self.min_delta, self.delta, self.max_delta = nmn, nd, nmx

    # ------------------------------------------------------------------ stack ops (390-486)
    def at(self, i):
        assert self.min_delta <= i, "at(%d) below min_delta %d" % (i, self.min_delta)
        return self.slots.get(i)

    def get(self, i):
        assert i <= self.top
        e = self.at(i)
        return self.hold(e)

    def pop(self):
        e = self.slots.pop(self.top)
        e.indices.discard(self.top)
        self.top -= 1
        return e                    # moved reference

    def push(self, e):
        self.top += 1
        assert self.top not in e.indices
        e.indices.add(self.top)
        self._set_slot(self.top, e)

    def push_deferred_comparison(self, comp):
        self.top += 1
        e = self.new_elem()
        e.indices.add(self.top)
        assert self.dc_e is None
        self.dc_e = e
        self.dc_comp = comp
        self._set_slot(self.top, e)

    def negate_if_deferred_comparison(self, e):          # 420
        if self.dc_e is e:
            if self.dc_ne is not None:
                return self.hold(self.at(min(self.dc_ne.indices)))
            d = self.new_elem()
            self.dc_ne = d
            return d
        if self.dc_ne is e:
            if self.dc_e is not None:
                return self.hold(self.at(min(self.dc_e.indices)))
            d = self.new_elem()
            self.dc_e = d
            return d
        return None

    def push_literal(self, x):
        self.top += 1
        e = self.new_elem()
        e.lit = x
        e.tag = ("lit", x)
        e.indices.add(self.top)
        self._set_slot(self.top, e)

    def dup(self, i):
        assert i <= self.top
        self.push(self.hold(self.at(i)))

    def swap(self, si):
        assert si < self.top
        t = self.slots[self.top]
        e = self.slots[si]
        t.indices.discard(self.top)
        e.indices.discard(si)
        t.indices.add(si)
        e.indices.add(self.top)
        self.slots[self.top] = e
        self.slots[si] = t

    def has_dc(self):
        return self.dc_e is not None or self.dc_ne is not None

    def stack_discharge_dc(self):                          # 488
        dc = (self.dc_e, self.dc_ne, self.dc_comp)
        self.dc_e = self.dc_ne = None
        return dc

    # ------------------------------------------------------------------ allocation (520-890)
    def find_available_stack_offset(self, preferred, moved_from):       # 520
        if "lowest-offset-ignores-occupancy" in self.faults:
            cands = [o for o in range(self.min_delta, self.max_delta)]
            return (min(cands) if cands else preferred, moved_from)
        if preferred in self.available:
            self.c("find_available_stack_offset: preferred")
            return (preferred, moved_from)
        self.c("find_available_stack_offset: lowest available (preferred occupied)")
        if not self.available:
            raise Violation("find_available_stack_offset: no available offset (MONAD_ASSERT)")
        return (min(self.available), moved_from)

    def _insert_off_unchecked(self, e, off):
        """Elem::insert_stack_offset; under the occupancy fault the erase may miss (no abort)"""
        if "lowest-offset-ignores-occupancy" in self.faults:
            e.so = off
            self.available.discard(off[0])
            return
        e.insert_stack_offset(off)

    def find_stack_elem_for_avx_reg_spill(self):          # 530
        assert not self.free_avx
        for i in range(AVX_REG_COUNT):
            e = self.avx_elems[i]
            if e is None or e.ra != 0:
                continue
            return e
        raise Violation("find_stack_elem_for_avx_reg_spill: MONAD_ABORT")

    def spill_avx_reg_elem(self, e):                       # 553
        self.c("spill_avx_reg")
        e.remove_avx_reg()
        if e.so is not None or e.g is not None or e.lit is not None:
            return None
        off = self.find_available_stack_offset(e.preferred_stack_offset(), "AvxReg")
        self._insert_off_unchecked(e, off)
        return e

    def spill_general_reg(self):                           # 583
        assert not self.free_gen
        best_index, best_score = 0, -1
        for i in range(GENERAL_REG_COUNT):
            e = self.gen_elems[i]
            if e is None or e.rg != 0:
                continue
            score = 0
            if e.so is not None:
                score |= 4
            if e.lit is not None:
                score |= 2
            if e.a is not None:
                score |= 1
            if score > best_score:
                best_score, best_index = score, i
        if best_score < 0:
            raise Violation("spill_general_reg: MONAD_ASSERT(best_score >= 0)")
        return self.spill_general_reg_elem(self.gen_elems[best_index])

    def spill_general_reg_elem(self, e):                   # 619
        self.c("spill_general_reg")
        e.remove_general_reg()
        if e.so is not None or e.a is not None or e.lit is not None:
            return None
        off = self.find_available_stack_offset(e.preferred_stack_offset(), "GprReg")
        self._insert_off_unchecked(e, off)
        return e

    def missing_spill_count(self):                         # 633
        c = 0
        for i in range(self.min_delta, self.top + 1):
            e = self.slots[i]
            c += (e.so is None or e.so[0] != i)
        return c

    def stack_insert_stack_offset(self, e, preferred, moved_from):     # 724
        if e.so is not None:
            return
        off = self.find_available_stack_offset(preferred, moved_from)
        self._insert_off_unchecked(e, off)

    def stack_insert_avx_reg(self, e):                     # 741 / 755
        if e.a is not None:
            return None
        spill = self.spill_avx_reg_elem(self.find_stack_elem_for_avx_reg_spill()) if not self.free_avx else None
        off = spill.so if spill is not None else None
        e.insert_avx_reg()
        return off

    def stack_insert_general_reg(self, e):                 # 769
        if e.g is not None:
            return None
        spill = self.spill_general_reg() if not self.free_gen else None
        off = spill.so if spill is not None else None
        e.insert_general_reg()
        return off

    def alloc_stack_offset(self, preferred, prev):         # 789
        e = self.new_elem()
        self.stack_insert_stack_offset(e, preferred, prev)
        return e

    def release_avx_reg_stack(self, e):                    # 821
        if not e.pending:
            self._rd("a", e.a, e, "release_avx_reg")
        d = self.new_elem()
        self.move_avx_reg(e, d)
        d.pending = True
        return d

    def move_avx_reg(self, src, dst):                      # 828
        r = src.a
        assert self.avx_elems[r] is src
        dst.a = r
        if "release-keeps-owner" not in self.faults:
            src.a = None
        self.avx_elems[r] = dst

    def release_general_reg_stack(self, e):                # 837
        if not e.pending:
            self._rd("g", e.g, e, "release_general_reg")
        d = self.new_elem()
        self.move_general_reg(e, d)
        d.pending = True
        return d

    def move_general_reg(self, src, dst):                  # 849
        r = src.g
        assert self.gen_elems[r] is src
        dst.g = r
        if "release-keeps-owner" not in self.faults:
            src.g = None
        self.gen_elems[r] = dst

    def swap_general_regs_stack(self, e1, e2):             # 858
        r1, r2 = e1.g, e2.g
        assert self.gen_elems[r1] is e1 and self.gen_elems[r2] is e2
        e1.g, e2.g = r2, r1
        self.gen_elems[r1] = e2
        self.gen_elems[r2] = e1

    def spill_all_caller_save_general_regs_stack(self):    # 654
        ret = []
        for i in range(1, GENERAL_REG_COUNT):
            e = self.gen_elems[i]
            if e is None:
                continue
            if e.rg != 0:
                raise Violation("spill_all_caller_save_general_regs: reserved (MONAD_ASSERT)")
            reg = e.g
            e.remove_general_reg()
            if e.so is None and e.a is None and e.lit is None:
                off = self.find_available_stack_offset(e.preferred_stack_offset(), "GprReg")
                self._insert_off_unchecked(e, off)
                ret.append((reg, off))
        return ret

    def spill_avx_reg_range_stack(self, first):            # 684
        ret = []
        for i in range(first, AVX_REG_COUNT):
            e = self.avx_elems[i]
            if e is None:
                continue
            if e.ra != 0:
                raise Violation("spill_avx_reg_range: reserved (MONAD_ASSERT)")
            reg = e.a
            e.remove_avx_reg()
            if e.so is None and e.g is None and e.lit is None:
                off = self.find_available_stack_offset(e.preferred_stack_offset(), "AvxReg")
                self._insert_off_unchecked(e, off)
                ret.append((reg, off))
        return ret

    # ------------------------------------------------------------------ reservations (RegReserv)
    def reserve(self, *es):
        for e in es:
            e.rg += 1
            e.ra += 1

    def unreserve(self, *es):
        for e in es:
            e.rg -= 1
            e.ra -= 1

    # ================================================================== machine primitives
    def _rd(self, kind, idx, e, what):
        v = {"g": self.M.g, "a": self.M.a}[kind][idx] if kind != "m" else self.M.mem.get(idx, ("garbage", -1))
        if e is not None and not e.pending and v != e.tag:
            self.flag("read of %s%s for %r: holds %r, element tag %r (%s)" % (kind, idx, e, v, e.tag, what))
        return v

    def w_g(self, r, v):
        self.M.g[r] = v

    def w_a(self, r, v):
        self.M.a[r] = v

    def w_m(self, off, v):
        self.M.mem[off] = v
        self.M.writes += 1

    def c(self, k):
        self.cov[k] = self.cov.get(k, 0) + 1

    def flag(self, msg):
        self.violations.append(dict(where=self.where, msg=msg))

    def val_of(self, e, what="operand"):
        """read the element's value from its best location, checking it"""
        if e.g is not None:
            return self._rd("g", e.g, e, what)
        if e.a is not None:
            return self._rd("a", e.a, e, what)
        if e.so is not None:
            return self._rd("m", e.so[0], e, what)
        if e.lit is not None:
            return ("lit", e.lit)
        if e.pending:
            return e.tag
        self.flag("read of %r with no location (%s)" % (e, what))
        return None

    def read_all(self, e, what):
        for k, i in (("g", e.g), ("a", e.a)):
            if i is not None:
                self._rd(k, i, e, what)
        if e.so is not None:
            self._rd("m", e.so[0], e, what)

    def define(self, e):
        """the op wrote e's value into e's register (e is a freshly allocated result)"""
        e.pending = False
        if e.g is not None:
            self.w_g(e.g, e.tag)
        if e.a is not None:
            self.w_a(e.a, e.tag)

    # ================================================================== emitter.cpp allocator functions
    def mov_general_reg_to_mem_off(self, r, off):          # 1903 into a stack offset
        self.w_m(off, self.M.g[r])

    def alloc_avx_reg(self):                               # 1109
        e = self.new_elem()
        off = self.stack_insert_avx_reg(e)
        if off is not None:
            self.w_m(off[0], self.M.a[e.a])
        e.pending = True
        return e

    def insert_avx_reg_without_reserv(self, e):            # 1120
        off = self.stack_insert_avx_reg(e)
        if off is not None:
            self.w_m(off[0], self.M.a[e.a])

    def insert_avx_reg(self, e):                           # 1129
        off = self.stack_insert_avx_reg(e)
        if off is not None:
            self.w_m(off[0], self.M.a[e.a])

    def alloc_general_reg(self):                           # 1139
        e = self.new_elem()
        off = self.stack_insert_general_reg(e)
        if off is not None:
            self.mov_general_reg_to_mem_off(e.g, off[0])
        e.pending = True
        return e

    def insert_general_reg(self, e):                       # 1149
        off = self.stack_insert_general_reg(e)
        if off is not None:
            self.mov_general_reg_to_mem_off(e.g, off[0])

    def is_live(self, e, live=()):                         # 1236
        return e.is_on_stack() or any(e is x for x in live)

    def release_general_reg(self, elem, live=()):          # 1161
        if self.is_live(elem, live) and elem.so is None and elem.lit is None and elem.a is None:
            if self.free_gen:
                self.c("release_general_reg: copy to free reg + swap")
                elem.rg += 1
                n = self.alloc_general_reg()
                elem.rg -= 1
                v = self._rd("g", elem.g, elem, "release_general_reg copy")
                self.w_g(n.g, v)                       # mov_general_reg_to_gpq256
                self.swap_general_regs_stack(elem, n)
                n.pending = True
                return n
            self.c("release_general_reg: spill to stack offset")
            self.mov_general_reg_to_stack_offset(elem)
        return self.release_general_reg_stack(elem)

    def release_volatile_general_reg(self, live=()):       # 1186
        v = self.gen_elems[VOLATILE_GENERAL_REG]
        if v is not None:
            self.hold(v)
            n = self.release_general_reg(v, live)
            self.drop(n)
            self.drop(v)

    def alloc_or_release_general_reg(self, elem, live=()):  # 1204
        if self.is_live(elem, live):
            if self.free_gen or (elem.so is None and elem.a is None and elem.lit is None):
                elem.rg += 1
                n = self.alloc_general_reg()
                elem.rg -= 1
                return n
        return self.release_general_reg_stack(elem)

    def alloc_or_release_avx_reg(self, elem, live=()):     # 1220
        if self.is_live(elem, live):
            if self.free_avx or (elem.so is None and elem.g is None and elem.lit is None):
                elem.ra += 1
                n = self.alloc_avx_reg()
                elem.ra -= 1
                return n
        return self.release_avx_reg_stack(elem)

    def spill_all_caller_save_general_regs(self):          # 1084
        for reg, off in self.spill_all_caller_save_general_regs_stack():
            self.w_m(off[0], self.M.g[reg])

    def spill_avx_reg_range(self, start):                  # 1097
        self.c("spill_avx_reg_range(%d)" % start)
        for reg, off in self.spill_avx_reg_range_stack(start):
            self.w_m(off[0], self.M.a[reg])

    def spill_caller_save_regs(self, spill_avx):           # 1073
        self.spill_all_caller_save_general_regs()
        if spill_avx:
            self.spill_avx_reg_range(0)

    # moves (2125-2303)
    def mov_avx_reg_to_stack_offset(self, e, preferred=None):           # 2189/2195
        if preferred is None:
            preferred = e.preferred_stack_offset()
        self.stack_insert_stack_offset(e, preferred, "AvxReg")
        self.w_m(e.so[0], self._rd("a", e.a, e, "mov_avx_reg_to_stack_offset"))

    def mov_general_reg_to_stack_offset(self, e, preferred=None):       # 2204/2216
        if preferred is None:
            preferred = e.preferred_stack_offset()
        self.stack_insert_stack_offset(e, preferred, "GprReg")
        self.w_m(e.so[0], self._rd("g", e.g, e, "mov_general_reg_to_stack_offset"))

    def mov_literal_to_stack_offset(self, e, preferred=None):           # 2231/2237
        if preferred is None:
            preferred = e.preferred_stack_offset()
        self.stack_insert_stack_offset(e, preferred, "AvxReg")
        self.mov_literal_to_avx_reg(e)                                  # mov_literal_to_mem<true,true>
        self.w_m(e.so[0], self.M.a[e.a])

    def mov_stack_elem_to_stack_offset(self, e, preferred=None):        # 2125/2142
        if e.so is not None:
            return
        if e.a is not None:
            self.mov_avx_reg_to_stack_offset(e, preferred)
        elif e.g is not None:
            self.mov_general_reg_to_stack_offset(e, preferred)
        else:
            assert e.lit is not None
            self.mov_literal_to_stack_offset(e, preferred)

    def mov_general_reg_to_avx_reg(self, e):               # 2160
        self.reserve(e)
        self.insert_avx_reg(e)
        t = self.alloc_avx_reg()
        self.w_a(e.a, self._rd("g", e.g, e, "mov_general_reg_to_avx_reg"))
        self.w_a(t.a, ("garbage", "mov_words_tmp"))
        self.drop(t)
        self.unreserve(e)

    def mov_literal_to_avx_reg(self, e):                   # 2173
        self.reserve(e)
        self.insert_avx_reg(e)
        self.w_a(e.a, ("lit", e.lit))
        self.unreserve(e)

    def mov_stack_offset_to_avx_reg(self, e):              # 2180
        self.reserve(e)
        self.insert_avx_reg(e)
        self.w_a(e.a, self._rd("m", e.so[0], e, "mov_stack_offset_to_avx_reg"))
        self.unreserve(e)

    def mov_avx_reg_to_general_reg(self, e, preferred=None):   # 2249/2255
        self.mov_avx_reg_to_stack_offset(e, preferred)
        self.mov_stack_offset_to_general_reg(e)

    def mov_literal_to_general_reg(self, e):               # 2262
        self.reserve(e)
        self.insert_general_reg(e)
        self.w_g(e.g, ("lit", e.lit))
        self.unreserve(e)

    def mov_stack_offset_to_general_reg(self, e):          # 2270
        self.reserve(e)
        self.insert_general_reg(e)
        self.w_g(e.g, self._rd("m", e.so[0], e, "mov_stack_offset_to_general_reg"))
        self.unreserve(e)

    def mov_stack_elem_to_general_reg(self, e):            # 2090
        if e.g is not None:
            return
        if e.lit is not None:
            self.mov_literal_to_general_reg(e)
        elif e.so is not None:
            self.mov_stack_offset_to_general_reg(e)
        else:
            self.mov_avx_reg_to_general_reg(e)

    def mov_stack_elem_to_avx_reg(self, e):                # 2100 region
        if e.a is not None:
            return
        if e.lit is not None:
            self.mov_literal_to_avx_reg(e)
        elif e.so is not None:
            self.mov_stack_offset_to_avx_reg(e)
        else:
            self.mov_general_reg_to_avx_reg(e)

    def revertible_mov_stack_offset_to_general_reg(self, e):   # 2279
        self.c("revertible_mov_stack_offset_to_general_reg" + ("" if self.free_gen else " (spill)"))
        spill = None if self.free_gen else self.spill_general_reg()
        x = self.new_elem()
        self.stack_insert_general_reg(x)
        self.move_general_reg(x, e)
        self.drop(x)
        if spill is not None:
            self.w_m(spill.so[0], self.M.g[e.g])
        self.w_g(e.g, self._rd("m", e.so[0], e, "revertible_mov_stack_offset_to_general_reg"))
        return spill

    # ------------------------------------------------------------------ deferred comparisons (1694, 1728)
    def discharge_deferred_comparison_elem(self, e):
        self.insert_avx_reg_without_reserv(e)
        self.w_a(e.a, e.tag)                       # setcc al; movzx eax; vmovd

    def discharge(self):
        if not self.has_dc():
            return
        e, ne, _ = self.stack_discharge_dc()
        if e is not None:
            self.discharge_deferred_comparison_elem(e)
        if ne is not None:
            self.discharge_deferred_comparison_elem(ne)

    # ------------------------------------------------------------------ write_to_final_stack_offsets (1384)
    def write_to_final_stack_offsets(self):
        if self.has_dc():
            raise Violation("write_to_final_stack_offsets with deferred comparison (MONAD_ASSERT)")
        top, mn = self.top, self.min_delta
        if top < mn:
            return
        M = self.M
        spill_elem = None
        spill_new = False
        if not self.free_avx:
            self.c("final: spill_elem (no free avx)")
            spill_elem = self.find_stack_elem_for_avx_reg_spill()
            spill_new = self.spill_avx_reg_elem(spill_elem) is not None
            if spill_new:
                self.c("final: spill_elem got new offset")
        init1 = self.new_elem()
        assert self.stack_insert_avx_reg(init1) is None
        init_yx1 = init1.a
        yx1 = init_yx1
        if spill_new:
            self.w_m(spill_elem.so[0], M.a[init_yx1])
        dep = {}
        elems = []

        def dc(e):
            return min(e.indices)
        for i in range(mn, top + 1):
            d = self.slots[i]
            if d.g is None and d.a is None and d.so is None and d.lit is None:
                self.flag("write_to_final: element at %d has no location" % i)
            if i != min(d.indices):
                continue
            elems.append(d)
            dep.setdefault(dc(d), 0)
            if d.so is None:
                continue
            off = d.so[0]
            if off > top:
                continue
            e = self.slots[off]
            if e is d or d.a is not None:
                continue
            dep[dc(e)] = dep.get(dc(e), 0) + 1
            self.c("final: dependency")
        non_dep = [e for e in elems if dep[dc(e)] == 0]
        temp_x = None
        if self.free_avx:
            t = self.new_elem()
            self.stack_insert_avx_reg(t)
            temp_x = t.a
            self.drop(t)                     # freed at lambda return
        while non_dep:
            d = non_dep.pop()
            idx = sorted(d.indices)
            it = 0
            if d.a is not None:
                yx1 = d.a
            if len(idx) == 1 and d.so is not None and d.so[0] == idx[0]:
                continue
            if d.a is None:
                if d.so is not None:
                    M.a[yx1] = self._rd("m", d.so[0], d, "final: load stack offset")
                elif d.lit is not None:
                    M.a[yx1] = ("lit", d.lit)
                elif temp_x is not None and len(idx) > 1:
                    M.a[yx1] = self._rd("g", d.g, d, "final: mov_words_to_ymm")
                    M.a[temp_x] = ("garbage", "temp_x")
                else:
                    v = self._rd("g", d.g, d, "final: gpr to final")
                    self.w_m(idx[0], v)
                    it = 1
                    if it < len(idx):
                        M.a[yx1] = M.mem[idx[0]]
            else:
                self._rd("a", d.a, d, "final: avx source")
            for k in range(it, len(idx)):
                if d.so is None or d.so[0] != idx[k]:
                    self.w_m(idx[k], M.a[yx1])
            if d.a is None and d.so is not None:
                i = d.so[0]
                if i > self.top:
                    continue
                e = self.slots[i]
                if e is d:
                    continue
                assert dep[dc(e)] > 0
                dep[dc(e)] -= 1
                if dep[dc(e)] == 0:
                    non_dep.append(e)
        yx2 = yx1
        if self.free_avx:
            y = self.new_elem()
            self.stack_insert_avx_reg(y)
            yx2 = y.a
            self.drop(y)
        yx1 = init_yx1
        if yx1 == yx2:
            self.flag("write_to_final: yx1 == yx2 (MONAD_DEBUG_ASSERT only)")
        for e in elems:
            if dep[dc(e)] == 0:
                continue
            self.c("final: cycle")
            cycle = []
            d = e
            while True:
                if dep[dc(d)] != 1 or d.a is not None or d.so is None:
                    self.flag("write_to_final: cycle invariant broken at %r" % d)
                    break
                dep[dc(d)] = 0
                cycle.append(d)
                d = self.slots[d.so[0]]
                if d is e:
                    break
            M.a[yx1] = self._rd("m", cycle[-1].so[0], cycle[-1], "final: cycle head")
            for k in range(len(cycle) - 1, 0, -1):
                M.a[yx2] = self._rd("m", cycle[k - 1].so[0], cycle[k - 1], "final: cycle next")
                for i in sorted(cycle[k].indices):
                    self.w_m(i, M.a[yx1])
                yx1, yx2 = yx2, yx1
            for i in sorted(e.indices):
                self.w_m(i, M.a[yx1])
        if spill_elem is not None:
            self.move_avx_reg(init1, spill_elem)
            if spill_new:
                spill_elem.remove_stack_offset()
        self.drop(init1)
        # block-exit check: every final stack offset holds its element
        for i in range(mn, top + 1):
            e = self.slots[i]
            want = e.tag
            if M.mem.get(i) != want:
                self.flag("write_to_final: final offset %d holds %r, element %r tag %r" % (i, M.mem.get(i), e, want))

    # ------------------------------------------------------------------ invariant check
    def check(self, held=()):
        live = {}
        for i in range(self.min_delta, self.top + 1):
            e = self.slots.get(i)
            if e is None:
                self.flag("slot %d empty" % i)
                continue
            if i not in e.indices:
                self.flag("slot %d element %r lacks index" % (i, e))
            live[e.id] = e
        for e in held:
            if e is not None and not e.destroyed:
                live[e.id] = e
        owners_off = {}
        for e in live.values():
            if e.pending:
                continue
            if e is self.dc_e or e is self.dc_ne:
                if e.g is not None or e.a is not None or e.so is not None:
                    self.flag("deferred comparison %r has a location" % e)
                continue
            if e.g is None and e.a is None and e.so is None and e.lit is None:
                self.flag("live %r has no location" % e)
            if e.g is not None:
                if self.gen_elems[e.g] is not e:
                    self.flag("gpr %d: %r claims it, owner map says %r" % (e.g, e, self.gen_elems[e.g]))
                if self.M.g[e.g] != e.tag:
                    self.flag("(1) gpr %d of %r holds %r" % (e.g, e, self.M.g[e.g]))
            if e.a is not None:
                if self.avx_elems[e.a] is not e:
                    self.flag("avx %d: %r claims it, owner map says %r" % (e.a, e, self.avx_elems[e.a]))
                if self.M.a[e.a] != e.tag:
                    self.flag("(1) avx %d of %r holds %r" % (e.a, e, self.M.a[e.a]))
            if e.so is not None:
                o = e.so[0]
                if o in owners_off and owners_off[o] is not e:
                    self.flag("(2) offset %d owned by %r and %r" % (o, owners_off[o], e))
                owners_off[o] = e
                if o in self.available:
                    self.flag("(2) offset %d of %r is in the available set" % (o, e))
                if self.M.mem.get(o) != e.tag:
                    self.flag("(1) offset %d of %r holds %r" % (o, e, self.M.mem.get(o)))
        # owner maps / free queues agree (2)
        claim_g, claim_a = {}, {}
        for e in self.alive.values():
            if e.g is not None:
                if e.g in claim_g:
                    self.flag("(2) gpr %d claimed by %r and %r" % (e.g, claim_g[e.g], e))
                claim_g[e.g] = e
            if e.a is not None:
                if e.a in claim_a:
                    self.flag("(2) avx %d claimed by %r and %r" % (e.a, claim_a[e.a], e))
                claim_a[e.a] = e
        for r in range(GENERAL_REG_COUNT):
            if (self.gen_elems[r] is None) != (r in self.free_gen):
                self.flag("(2) gpr %d owner map / free queue disagree" % r)
        for r in range(AVX_REG_COUNT):
            if (self.avx_elems[r] is None) != (r in self.free_avx):
                self.flag("(2) avx %d owner map / free queue disagree" % r)
        if len(set(self.free_avx)) != len(self.free_avx) or len(set(self.free_gen)) != len(self.free_gen):
            self.flag("(2) duplicate register in a free queue")
