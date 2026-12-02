"""Port of the Monad x86 emitter paths that carry the PoolManager's ledger values
(category-labs/monad @ 2690448babbf78f664611aa7c4382446ad1a174e, category/vm/compiler/ir/x86/emitter.cpp and
virtual_stack.cpp).

What is hand-ported: control flow, operand selection and the virtual-stack bookkeeping.
What is NOT hand-ported: every mnemonic.  `self.I(line, ops...)` looks the mnemonic up in the C++ text at that line
(cpptext.Cpp.mn); the add/adc, sub/sbb, and/or/xor and vpand/vpor/vpxor tables come from the macro text; the
argument-register table of runtime calls comes from the `switch` in RuntimeImpl::mov_arg.  Every ported method logs
its entry (`with self.F(name, defline)`), so transcribe.py can check the recorded call/instruction tree of a run
against the structure of the C++ body.

Ported methods (definition line in emitter.cpp):
  RuntimeImpl::pass 474, call_impl 483, mov_arg 554, mov_reg_arg 599, mov_stack_arg 611
  spill_caller_save_regs 1073, spill_all_caller_save_general_regs 1084, spill_avx_reg_range 1097, spill_all_avx_regs 1104
  alloc_avx_reg 1109, insert_avx_reg 1129, alloc_general_reg 1139, insert_general_reg 1149
  release_general_reg 1161 / 1196, release_volatile_general_reg 1186, discharge_deferred_comparison 1694
  mov_literal_to_mem 1870 / 1897, mov_general_reg_to_mem 1903, mov_general_reg_to_gpq256 1940, mov_literal_to_gpq256 1950
  mov_mem_to_gpq256 1970, mov_stack_offset_to_gpq256 1978, mov_stack_elem_low64_to_gpq 2010, mov_literal_to_ymm 2031
  mov_stack_elem_to_general_reg 2090, mov_stack_elem_to_stack_offset 2125, mov_literal_to_avx_reg 2173
  mov_stack_offset_to_avx_reg 2180, mov_avx_reg_to_stack_offset 2189 / 2195, mov_general_reg_to_stack_offset 2204/2210/2216
  mov_literal_to_stack_offset 2231 / 2237, mov_avx_reg_to_general_reg 2249 / 2255, mov_literal_to_general_reg 2262
  mov_stack_offset_to_general_reg 2270, mov_mem_be_to_general_reg 2305, bswap_to_ymm 2315, mov_mem_be_to_avx_reg 2340
  read_mem_be 2346, mov_stack_elem_to_mem_be 2360, sub 2447 / 2456, add 2490 / 2499, and_ 2738 / 2747, or_ 2799 / 2808
  xor_ 2862 / 2871, not_ 3065, gas 3106, address 3125, caller 3131, callvalue 3137, returndatasize 3152, mload 3345
  mstore 3362, call_runtime_impl 3476, read_context_address 3907, read_context_word 3953
  read_context_uint32_to_word 3967, prepare_general_dest_and_source 5643, get_general_dest_and_source 5723
  general_bin_instr 5771, get_una_arguments 5872, prepare_avx_or_general_arguments_commutative 5917
  get_avx_or_general_arguments_commutative 6061, avx_or_general_bin_instr 6111, is_bounded_by_bits 6197
  touch_memory 6277
virtual_stack.cpp: StackElem::insert_general_reg 172, insert_avx_reg 162, Stack::spill_general_reg 583 / 619,
  spill_avx_reg 544 / 556, spill_all_caller_save_general_regs 654, spill_avx_reg_range 684, insert_avx_reg 740,
  insert_general_reg 764, release_avx_reg 815, release_general_reg 831, swap_general_regs 853.

Lifetimes.  C++ elements are reference counted and free their locations when the last reference goes.  The port
frees explicitly (`self.st.drop`) at the statement where the last C++ reference ends; each such place is commented.
"""
import os, re, sys
from contextlib import contextmanager
from z3 import *
from mach import X86, Mem, R32, Y, Xm, Label, limbs, cat, bswap, M64, W256, fresh
from cpptext import Cpp

GPQ = [["r12", "r13", "r14", "r15"], ["r8", "r9", "r10", "r11"], ["rcx", "rsi", "rdx", "rdi"]]
OPLOG = {}                  # (C++ line, k) -> [(table index, operands as emitted by the port)], for the operand listing
VOLATILE = 2
OFFSET_BITS = 28            # runtime::Memory::offset_bits (types.hpp)
BV = lambda x, n=64: BitVecVal(x, n)


class Lit:
    """A literal as the emitter sees it.  Each limb has a class; emitter decisions read the class only.
       Z zero | F all ones | P non-zero, < 2^31 | N sign-extended negative, not all ones (P, N: `bounded`, fits imm32)
       V in [2^31, 2^32) (fits uint32, not imm32) | U anything wider
       B = P or N, X = V or U (used when the finer split cannot influence a decision)"""

    def __init__(self, name, cls=None, value=None):
        self.cons = []
        if value is not None:
            self.limbs = [BV((value >> (64 * i)) & M64) for i in range(4)]
            cls = "".join(self.classify((value >> (64 * i)) & M64) for i in range(4))
        else:
            self.limbs = []
            for i, c in enumerate(cls):
                v = BitVec("%s_l%d" % (name, i), 64)
                bounded = SignExt(32, Extract(31, 0, v)) == v
                if c == "Z":
                    v = BV(0)
                elif c == "F":
                    v = BV(M64)
                elif c == "P":
                    self.cons += [v != 0, ULT(v, 1 << 31)]
                elif c == "N":
                    self.cons += [bounded, UGE(v, 1 << 63), v != BV(M64)]
                elif c == "B":
                    self.cons += [bounded, v != 0, v != BV(M64)]
                elif c == "V":
                    self.cons += [UGE(v, 1 << 31), ULT(v, 1 << 32)]
                elif c == "U":
                    self.cons += [Not(bounded), UGE(v, 1 << 32)]
                elif c == "X":
                    self.cons += [Not(bounded)]
                else:
                    raise ValueError(c)
                self.limbs.append(v)
        self.cls = cls
        self.value = cat(self.limbs)

    @staticmethod
    def classify(x):
        if x == 0:
            return "Z"
        if x == M64:
            return "F"
        if x < 1 << 31:
            return "P"
        if x >= M64 + 1 - (1 << 31):
            return "N"
        if x < 1 << 32:
            return "V"
        return "U"

    # decisions of the emitter, all functions of the classes
    def is_zero(self):
        return self.cls == "ZZZZ"

    def is_max(self):
        return self.cls == "FFFF"

    def limb_bounded(self, i):          # is_uint64_bounded<int32_t> :247
        return self.cls[i] in "ZFPNB"

    def bounded(self):                  # is_literal_bounded :264
        return all(self.limb_bounded(i) for i in range(4))

    def limb_zero(self, i):
        return self.cls[i] == "Z"

    def limb_ones(self, i):
        return self.cls[i] == "F"

    def high_zero(self, k):             # limbs k..3 zero
        return all(c == "Z" for c in self.cls[k:])

    def fits_u32(self):
        if not self.high_zero(1):
            return False
        assert self.cls[0] not in "BX", "limb-0 class too coarse for mov_literal_to_ymm"
        return self.cls[0] in "ZPV"


class Elem:
    n = 0

    def __init__(self, value=None):
        Elem.n += 1
        self.id = Elem.n
        self.value = value
        self.greg = self.avx = self.soff = self.lit = None
        self.mf = None                  # StackOffset::moved_from : "Gpr" | "Avx" | "Unknown"
        self.on_stack = False
        self.rg = self.ra = 0           # reserve_general_reg_count_, reserve_avx_reg_count_
        self.tms = 0                    # touched_memory_size_
        self.dead = False
        self.kind = "?"
        self.name = "E%d" % self.id

    def __repr__(self):
        return "E%d(g=%s a=%s s=%s l=%s%s)" % (self.id, self.greg, self.avx, self.soff, self.lit.cls if self.lit else None,
                                               " live" if self.on_stack else "")


class Stack:
    """virtual_stack.cpp, the part the ported emitter paths use"""

    def __init__(self, n_avx=16):
        self.g = [None] * 3
        self.a = [None] * n_avx
        self.nso = 0
        self.freed_offsets = []

    def new(self, value=None):
        return Elem(value)

    def has_free_general_reg(self):
        return any(x is None for x in self.g)

    def has_free_avx_reg(self):
        return any(x is None for x in self.a)

    def general_reg_stack_elem(self, r):
        return self.g[r]

    def _new_offset(self, e, mf):       # Stack::insert_stack_offset :724 (a slot no other element owns)
        if e.soff is not None:
            return
        self.nso += 1
        e.soff = "S%d" % self.nso
        e.mf = mf

    def insert_stack_offset(self, e, mf):
        self._new_offset(e, mf)

    # StackElem::insert_general_reg :172 -- free_general_regs_ is a min-queue
    def _take_general(self, e):
        r = min(i for i in range(3) if self.g[i] is None)
        assert e.greg is None
        e.greg = r
        self.g[r] = e

    def _take_avx(self, e):
        r = min(i for i in range(len(self.a)) if self.a[i] is None)
        assert e.avx is None
        e.avx = r
        self.a[r] = e

    def spill_general_reg(self):        # :583
        assert not self.has_free_general_reg()
        best, score = None, -1
        for i in range(3):
            e = self.g[i]
            if e is None or e.rg != 0:
                continue
            s = (4 if e.soff else 0) | (2 if e.lit is not None else 0) | (1 if e.avx is not None else 0)
            if s > score:
                best, score = i, s
        assert score >= 0, "no general register can be spilled"
        return self.spill_general_reg_elem(self.g[best])

    def spill_general_reg_elem(self, e):    # :619
        self.g[e.greg] = None
        e.greg = None
        if e.soff or e.avx is not None or e.lit is not None:
            return None
        self._new_offset(e, "Gpr")
        return e

    def spill_avx_reg(self):            # :544 / :556
        assert not self.has_free_avx_reg()
        for i in range(len(self.a)):
            e = self.a[i]
            if e is None or e.ra != 0:
                continue
            self.a[i] = None
            e.avx = None
            if e.soff or e.greg is not None or e.lit is not None:
                return None
            self._new_offset(e, "Avx")
            return e
        raise AssertionError("no AVX register can be spilled")

    def insert_general_reg(self, e):    # :764 -> spill offset or None
        if e.greg is not None:
            return None
        sp = self.spill_general_reg() if not self.has_free_general_reg() else None
        off = sp.soff if sp is not None else None
        self._take_general(e)
        return off

    def insert_avx_reg(self, e):        # :740
        if e.avx is not None:
            return None
        sp = self.spill_avx_reg() if not self.has_free_avx_reg() else None
        off = sp.soff if sp is not None else None
        self._take_avx(e)
        return off

    def release_general_reg(self, e):   # :831 / :844
        d = self.new(e.value)
        d.greg = e.greg
        e.greg = None
        self.g[d.greg] = d
        return d

    def release_avx_reg(self, e):       # :815 / :822
        d = self.new(e.value)
        d.avx = e.avx
        e.avx = None
        self.a[d.avx] = d
        return d

    def swap_general_regs(self, e1, e2):    # :853
        e1.greg, e2.greg = e2.greg, e1.greg
        self.g[e1.greg], self.g[e2.greg] = e1, e2

    def spill_all_caller_save_general_regs(self):   # :654
        ret = []
        for i in (1, 2):
            e = self.g[i]
            if e is None:
                continue
            assert e.rg == 0
            self.g[i] = None
            e.greg = None
            if not e.soff and e.avx is None and e.lit is None:
                self._new_offset(e, "Gpr")
                ret.append((i, e.soff))
        return ret

    def spill_avx_reg_range(self, first):   # :684
        ret = []
        for i in range(first, len(self.a)):
            e = self.a[i]
            if e is None:
                continue
            assert e.ra == 0
            self.a[i] = None
            e.avx = None
            if not e.soff and e.greg is None and e.lit is None:
                self._new_offset(e, "Avx")
                ret.append((i, e.soff))
        return ret

    def drop(self, e):                  # ~StackElem :240 (only when nothing references the element)
        if e is None or e.dead or e.on_stack:
            return
        assert e.rg == 0 and e.ra == 0, "dropping a reserved element"
        e.dead = True
        if e.greg is not None:
            self.g[e.greg] = None
        if e.avx is not None:
            self.a[e.avx] = None
        if e.soff:
            self.freed_offsets.append(e.soff)


class Node:
    def __init__(self, name, defline):
        self.name, self.defline, self.ch = name, defline, []


class Emitter:
    def __init__(self, cpp, n_avx=16, neg=None):
        self.cpp = cpp
        self.m = X86()
        self.m.neg = neg
        self.st = Stack(n_avx)
        self.neg = neg
        self.cons = []
        self.ro = 0
        self.root = Node("<root>", 0)
        self.cur = self.root
        self.errors = []                # transcription lookups that failed
        self.labels = 0
        self.stack_out = []             # elements pushed by the op
        self.rodata = {}

    # ------------------------------------------------------------------ logging
    @contextmanager
    def F(self, name, defline):
        n = Node(name, defline)
        self.cur.ch.append(n)
        prev, self.cur = self.cur, n
        try:
            yield
        finally:
            self.cur = prev

    def I(self, line, *ops, k=0, table=None, ix=None):
        """emit the k-th assembler call written on `line` of emitter.cpp"""
        try:
            mn = self.cpp.mn(line, k)
        except KeyError as ex:
            self.errors.append(str(ex))
            self.cur.ch.append(("ins", "<missing>", line))
            return
        self.cur.ch.append(("ins", mn, line))
        OPLOG.setdefault((line, k), []).append((ix, ", ".join("imm" if isinstance(o, BitVecRef) else (hex(o) if isinstance(o, int) else repr(o)) for o in ops)))
        if mn.startswith("*"):
            mn = table[mn[1:]][ix if len(table[mn[1:]]) > 1 else 0]
        f = getattr(self.m, mn, None) or getattr(self.m, mn + "_")
        f(*ops)

    @contextmanager
    def reserv(self, *elems, g=True, a=True):
        for e in elems:
            e.rg += g
            e.ra += a
        try:
            yield
        finally:
            for e in elems:
                e.rg -= g
                e.ra -= a

    def label(self, name):
        self.labels += 1
        return Label("%s%d" % (name, self.labels))

    # ------------------------------------------------------------------ operand helpers (no code)
    def smem(self, soff):               # stack_offset_to_mem :118
        return Mem(soff, 0)

    def is_live(self, e, live=()):      # :1236
        return e.on_stack or any(e is x for x in live)

    def ro_literal(self, lit):          # rodata_.add_literal
        self.ro += 1
        name = "RO%d" % self.ro
        for i in range(4):
            self.m.mem[(name, 8 * i)] = lit.limbs[3 - i] if self.neg == "rolimbrev" else lit.limbs[i]
        return Mem(name, 0)

    def ro_const(self, limbs_, size=8):  # rodata_.add32 / add8 / add4 with compile-time constants
        self.ro += 1
        name = "RO%d" % self.ro
        for i, v in enumerate(limbs_):
            self.m.mem[(name, 8 * i)] = v if not isinstance(v, int) else BV(v)
        return Mem(name, 0, size)

    def place(self, e):
        """write the element's value to every location it claims (initial machine state)"""
        m = self.m
        if e.greg is not None:
            self.st.g[e.greg] = e
            for r, v in zip(GPQ[e.greg], limbs(e.value)):
                m.reg[r] = v
        if e.soff:
            for i, v in enumerate(limbs(e.value)):
                m.mem[(e.soff, 8 * i)] = v
        if e.avx is not None:
            self.st.a[e.avx] = e
            m.ymm[e.avx] = e.value
        if e.lit is not None:
            self.cons += e.lit.cons
            self.cons.append(e.value == e.lit.value)

    def holds(self, e):
        """list of (location, term) the element claims now"""
        out = []
        if e.greg is not None:
            out.append(("g%d" % e.greg, cat([self.m.get(r) for r in GPQ[e.greg]])))
        if e.soff:
            out.append((e.soff, cat([self.m.cell(e.soff, 8 * i) for i in range(4)])))
        if e.avx is not None:
            out.append(("ymm%d" % e.avx, self.m.yget(e.avx)))
        if e.lit is not None:
            out.append(("lit", e.lit.value))
        return out

    # ================================================================== allocation
    def alloc_avx_reg(self):            # :1109
        with self.F("alloc_avx_reg", 1109):
            e = self.st.new()
            off = self.st.insert_avx_reg(e)
            if off is not None:
                self.I(1113, self.smem(off), Y(e.avx))
            return e

    def insert_avx_reg(self, e):        # :1129
        with self.F("insert_avx_reg", 1129):
            off = self.st.insert_avx_reg(e)
            if off is not None:
                self.I(1133, self.smem(off), Y(e.avx))

    def alloc_general_reg(self):        # :1139
        with self.F("alloc_general_reg", 1139):
            e = self.st.new()
            off = self.st.insert_general_reg(e)
            if off is not None:
                self.mov_general_reg_to_mem(e.greg, self.smem(off))
            return e

    def insert_general_reg(self, e):    # :1149
        with self.F("insert_general_reg", 1149):
            off = self.st.insert_general_reg(e)
            if off is not None:
                self.mov_general_reg_to_mem(e.greg, self.smem(off))

    def release_general_reg(self, e, live=()):      # :1161 (StackElem &)
        with self.F("release_general_reg", 1161):
            if self.is_live(e, live) and not e.soff and e.lit is None and e.avx is None:
                if self.st.has_free_general_reg():
                    e.rg += 1
                    n = self.alloc_general_reg()
                    e.rg -= 1
                    self.mov_general_reg_to_gpq256(e.greg, GPQ[n.greg])
                    self.st.swap_general_regs(e, n)
                    n.value = e.value
                    return n
                else:
                    self.mov_general_reg_to_stack_offset_ref(e)
            return self.st.release_general_reg(e)

    def release_general_reg_ref(self, e, live=()):  # :1196 (StackElemRef)
        with self.F("release_general_reg", 1196):
            return self.release_general_reg(e, live)

    def release_volatile_general_reg(self, live=()):    # :1186
        with self.F("release_volatile_general_reg", 1186):
            v = self.st.general_reg_stack_elem(VOLATILE)
            if v is not None:
                n = self.release_general_reg(v, live)
                self.st.drop(n)         # (void): the released element dies at once, the register becomes free

    # ================================================================== spills around runtime calls
    def spill_caller_save_regs(self, spill_avx):    # :1073
        with self.F("spill_caller_save_regs", 1073):
            self.spill_all_caller_save_general_regs()
            if spill_avx:
                self.spill_all_avx_regs()

    def spill_all_caller_save_general_regs(self):   # :1084
        with self.F("spill_all_caller_save_general_regs", 1084):
            for reg, off in self.st.spill_all_caller_save_general_regs():
                gpq = GPQ[reg]
                m = self.smem(off)
                for i in range(4):
                    self.I(1091, m, gpq[3 - i] if self.neg == "limbrev" else gpq[i])
                    m = m.add(8)

    def spill_avx_reg_range(self, start):   # :1097
        with self.F("spill_avx_reg_range", 1097):
            for reg, off in self.st.spill_avx_reg_range(start):
                self.I(1100, self.smem(off), Y(reg))

    def spill_all_avx_regs(self):       # :1104
        with self.F("spill_all_avx_regs", 1104):
            self.spill_avx_reg_range(0)

    def discharge_deferred_comparison(self):    # :1694 -- the proofs start with no comparison pending
        with self.F("discharge_deferred_comparison", 1694):
            return

    # ================================================================== moves
    def mov_literal_to_mem_elem(self, remember, aligned, e, mem):   # :1870
        with self.F("mov_literal_to_mem", 1870):
            assert e.lit is not None
            tmp = None
            if remember:
                self.mov_literal_to_avx_reg(e)
                reg = e.avx
            else:
                tmp = self.alloc_avx_reg()
                reg = tmp.avx
                self.mov_literal_to_ymm(e.lit, reg)
            if aligned:
                self.I(1888, mem, Y(reg))
            else:
                self.I(1891, mem, Y(reg))
            if tmp is not None:
                self.st.drop(tmp)       # `elem = std::move(t)` : the temporary dies when the parameter does

    def mov_literal_to_mem_lit(self, aligned, lit, mem):    # :1897
        with self.F("mov_literal_to_mem", 1897):
            e = self.st.new(lit.value)  # stack_.alloc_literal(lit)
            e.lit = lit
            self.mov_literal_to_mem_elem(True, aligned, e, mem)
            self.st.drop(e)             # temporary StackElemRef argument

    def mov_general_reg_to_mem(self, reg, mem):     # :1903
        with self.F("mov_general_reg_to_mem", 1903):
            t = mem
            for r in GPQ[reg]:
                self.I(1908, t, r)
                t = t.add(8)

    def mov_general_reg_to_gpq256(self, reg, gpq):  # :1940
        with self.F("mov_general_reg_to_gpq256", 1940):
            t = GPQ[reg]
            if t is not gpq:
                for i in range(4):
                    self.I(1945, gpq[i], t[i])

    def mov_literal_to_gpq256(self, lit, gpq):      # :1950 (no deferred comparison: the else arm)
        with self.F("mov_literal_to_gpq256", 1950):
            for i in range(4):
                r = gpq[i]
                if lit.limb_zero(i):
                    self.I(1961, R32(r), R32(r))
                else:
                    self.I(1964, r, lit.limbs[i])

    def mov_mem_to_gpq256(self, mem, gpq):          # :1970
        with self.F("mov_mem_to_gpq256", 1970):
            for i in range(4):
                self.I(1973, gpq[i], mem)
                mem = mem.add(8)

    def mov_stack_offset_to_gpq256(self, soff, gpq):    # :1978
        with self.F("mov_stack_offset_to_gpq256", 1978):
            self.mov_mem_to_gpq256(self.smem(soff), gpq)

    def mov_stack_elem_low64_to_gpq(self, e, gp):   # :2010
        with self.F("mov_stack_elem_low64_to_gpq", 2010):
            if e.greg is not None:
                g = GPQ[e.greg]
                if g[0] != gp:
                    self.I(2016, gp, g[0])
            elif e.lit is not None:
                self.I(2020, gp, e.lit.limbs[0])
            elif e.avx is not None:
                self.I(2023, gp, Xm(e.avx))
            else:
                self.I(2027, gp, self.smem(e.soff))

    def mov_literal_to_ymm(self, lit, y):           # :2031
        with self.F("mov_literal_to_ymm", 2031):
            if lit.is_zero():
                self.I(2034, Y(y), Y(y), Y(y))
            elif lit.is_max():
                self.I(2037, Y(y), Y(y), Y(y))
            elif lit.cls == "FFZZ":
                self.I(2040, Xm(y), Xm(y), Xm(y))
            elif lit.fits_u32():
                self.I(2044, Xm(y), self.ro_const([lit.limbs[0]], 4))        # rodata_.add4(uint32_t(lit.value))
            elif lit.high_zero(1):
                self.I(2048, Xm(y), self.ro_const([lit.limbs[0]], 8))        # rodata_.add8
            elif lit.high_zero(2):
                self.I(2052, Xm(y), self.ro_const([lit.limbs[0], lit.limbs[1]], 16))     # rodata_.add16
            else:
                self.I(2056, Y(y), self.ro_literal(lit))

    def mov_stack_elem_to_general_reg(self, e):     # :2090
        with self.F("mov_stack_elem_to_general_reg", 2090):
            if e.greg is not None:
                return
            if e.lit is not None:
                self.mov_literal_to_general_reg(e)
            elif e.soff:
                self.mov_stack_offset_to_general_reg(e)
            else:
                self.mov_avx_reg_to_general_reg(e)

    def mov_stack_elem_to_stack_offset(self, e):    # :2125
        with self.F("mov_stack_elem_to_stack_offset", 2125):
            if e.soff:
                return
            if e.avx is not None:
                self.mov_avx_reg_to_stack_offset(e)
            elif e.greg is not None:
                self.mov_general_reg_to_stack_offset_rc(e)
            else:
                self.mov_literal_to_stack_offset(e)

    def mov_literal_to_avx_reg(self, e):            # :2173
        with self.F("mov_literal_to_avx_reg", 2173):
            self.insert_avx_reg(e)
            self.mov_literal_to_ymm(e.lit, e.avx)

    def mov_stack_offset_to_avx_reg(self, e):       # :2180
        with self.F("mov_stack_offset_to_avx_reg", 2180):
            self.insert_avx_reg(e)
            self.I(2184, Y(e.avx), self.smem(e.soff))

    def mov_avx_reg_to_stack_offset(self, e):       # :2189
        with self.F("mov_avx_reg_to_stack_offset", 2189):
            self.mov_avx_reg_to_stack_offset_pref(e)

    def mov_avx_reg_to_stack_offset_pref(self, e):  # :2195
        with self.F("mov_avx_reg_to_stack_offset", 2195):
            self.st.insert_stack_offset(e, "Avx")
            self.I(2201, self.smem(e.soff), Y(e.avx))

    def mov_general_reg_to_stack_offset_ref(self, e):   # :2204 (StackElem &)
        with self.F("mov_general_reg_to_stack_offset", 2204):
            self.mov_general_reg_to_stack_offset_pref(e)

    def mov_general_reg_to_stack_offset_rc(self, e):    # :2210 (StackElemRef)
        with self.F("mov_general_reg_to_stack_offset", 2210):
            self.mov_general_reg_to_stack_offset_pref(e)

    def mov_general_reg_to_stack_offset_pref(self, e):  # :2216
        with self.F("mov_general_reg_to_stack_offset", 2216):
            self.st.insert_stack_offset(e, "Gpr")
            self.mov_general_reg_to_mem(e.greg, self.smem(e.soff))

    def mov_literal_to_stack_offset(self, e):       # :2231
        with self.F("mov_literal_to_stack_offset", 2231):
            self.mov_literal_to_stack_offset_pref(e)

    def mov_literal_to_stack_offset_pref(self, e):  # :2237
        with self.F("mov_literal_to_stack_offset", 2237):
            self.st.insert_stack_offset(e, "Avx")
            self.mov_literal_to_mem_elem(True, True, e, self.smem(e.soff))

    def mov_avx_reg_to_general_reg(self, e):        # :2249
        with self.F("mov_avx_reg_to_general_reg", 2249):
            self.mov_avx_reg_to_general_reg_pref(e)

    def mov_avx_reg_to_general_reg_pref(self, e):   # :2255
        with self.F("mov_avx_reg_to_general_reg", 2255):
            self.mov_avx_reg_to_stack_offset_pref(e)
            self.mov_stack_offset_to_general_reg(e)

    def mov_literal_to_general_reg(self, e):        # :2262
        with self.F("mov_literal_to_general_reg", 2262):
            self.insert_general_reg(e)
            self.mov_literal_to_gpq256(e.lit, GPQ[e.greg])

    def mov_stack_offset_to_general_reg(self, e):   # :2270
        with self.F("mov_stack_offset_to_general_reg", 2270):
            self.insert_general_reg(e)
            self.mov_stack_offset_to_gpq256(e.soff, GPQ[e.greg])

    # ================================================================== big-endian memory words
    def mov_mem_be_to_general_reg(self, m, e):      # :2305
        with self.F("mov_mem_be_to_general_reg", 2305):
            gpq = GPQ[e.greg]
            for i in range(4):
                self.I(2310, gpq[3 - i], m)
                m = m.add(8)

    BSWAP_MASK = [0x0001020304050607, 0x08090a0b0c0d0e0f, 0x0001020304050607, 0x08090a0b0c0d0e0f]   # :2329

    def bswap_to_ymm(self, src, dst):               # :2315
        with self.F("bswap_to_ymm", 2315):
            if isinstance(src, Y):
                self.I(2323, Y(dst), src, 27)
            else:
                self.I(2327, Y(dst), src.sized(32), 27)
            t = self.ro_const(self.BSWAP_MASK, 32)
            self.I(2337, Y(dst), Y(dst), t)

    def mov_mem_be_to_avx_reg(self, m, e):          # :2340
        with self.F("mov_mem_be_to_avx_reg", 2340):
            self.bswap_to_ymm(m, e.avx)

    def read_mem_be(self, m):                       # :2346
        with self.F("read_mem_be", 2346):
            if self.st.has_free_general_reg():
                d = self.alloc_general_reg()
                self.mov_mem_be_to_general_reg(m, d)
                return d
            d = self.alloc_avx_reg()
            self.mov_mem_be_to_avx_reg(m, d)
            return d

    def mov_stack_elem_to_mem_be(self, e, m):       # :2360
        with self.F("mov_stack_elem_to_mem_be", 2360):
            if e.lit is not None:
                # bswap(literal) is folded at compile time (:2363); the swapped literal is a new Literal
                sw = _SwappedLit(e.lit)
                self.mov_literal_to_mem_lit(False, sw, m.sized(32))
            elif e.greg is not None:
                gpq = GPQ[e.greg]
                for i in range(4):
                    self.I(2369, m, gpq[3 - i])
                    m = m.add(8)
            else:
                with self.reserv(e, g=False):
                    tmp = self.alloc_avx_reg()
                    y = tmp.avx
                    if e.avx is not None:
                        self.bswap_to_ymm(Y(e.avx), y)
                    else:
                        self.bswap_to_ymm(self.smem(e.soff), y)
                    self.I(2384, m.sized(32), Y(y))
                self.st.drop(tmp)       # tmp_elem goes out of scope

    # ================================================================== SUB / ADD
    def sub(self, left, right):                     # :2447 wrapper
        with self.F("sub", 2447):
            r = self.sub3(left, right)
            self.push(r)
            return r

    def sub3(self, pre_dst, pre_src, live=()):      # :2456
        with self.F("sub", 2456):
            if pre_dst.lit is not None:
                if pre_src.lit is not None:
                    return self.fold(pre_dst.value - pre_src.value)
            elif pre_src.lit is not None and pre_src.lit.is_zero():
                return pre_dst
            with self.reserv(pre_dst, pre_src):
                self.discharge_deferred_comparison()
            dst, dl, src, sl = self.get_general_dest_and_source(False, pre_dst, pre_src, live)
            mac, args = self.cpp.macro_use(2481)
            self.general_bin_instr(self.table(mac, args), dst, dl, src, sl, lambda ix, lit, i: ix == 0 and lit.limb_zero(i))
            return dst

    def add(self, left, right):                     # :2490 wrapper
        with self.F("add", 2490):
            r = self.add3(left, right)
            self.push(r)
            return r

    def add3(self, pre_dst, pre_src, live=()):      # :2499
        with self.F("add", 2499):
            if pre_dst.lit is not None:
                if pre_src.lit is not None:
                    return self.fold(pre_dst.value + pre_src.value)
                elif pre_dst.lit.is_zero():
                    return pre_src
            elif pre_src.lit is not None and pre_src.lit.is_zero():
                return pre_dst
            with self.reserv(pre_dst, pre_src):
                self.discharge_deferred_comparison()
            dst, dl, src, sl = self.get_general_dest_and_source(True, pre_dst, pre_src, live)
            mac, args = self.cpp.macro_use(2527)
            self.general_bin_instr(self.table(mac, args), dst, dl, src, sl, lambda ix, lit, i: ix == 0 and lit.limb_zero(i))
            return dst

    def table(self, mac, args):
        fn, t = self.cpp.table(mac, args)
        t = {k: list(v) for k, v in t.items()}
        if self.neg == "adc2add" and args == ("add", "adc"):
            for k in ("GG", "GM", "GI", "MG", "MI"):
                t[k][2] = t[k][0]
        if self.neg == "dropborrow" and args == ("sub", "sbb"):
            for k in ("GG", "GM", "GI", "MG", "MI"):
                t[k][2] = t[k][0]
        return t

    def fold(self, value):
        e = self.st.new(simplify(value))
        e.lit = Lit("fold", value=e.value.as_long()) if is_bv_value(e.value) else _FoldedLit(e.value)
        e.kind = "folded literal"
        return e

    def push(self, e):
        e.on_stack = True
        self.stack_out.append(e)

    # ================================================================== AND / OR / XOR / NOT
    def and_(self, left, right):                    # :2738
        with self.F("and_", 2738):
            r = self.and3(left, right)
            self.push(r)
            return r

    def and3(self, pre_dst, pre_src, live=()):      # :2747
        with self.F("and_", 2747):
            if pre_dst.lit is not None:
                if pre_src.lit is not None:
                    return self.fold(pre_dst.value & pre_src.value)
                if pre_dst.lit.is_max():
                    return pre_src
                if pre_dst.lit.is_zero():
                    return self.fold(BV(0, 256))
            elif pre_src.lit is not None:
                if pre_src.lit.is_max():
                    return pre_dst
                if pre_src.lit.is_zero():
                    return self.fold(BV(0, 256))
            with self.reserv(pre_dst, pre_src):
                self.discharge_deferred_comparison()
            dst, left, ll, right, rl = self.get_avx_or_general_arguments_commutative(pre_dst, pre_src, live)
            mac, args = self.cpp.macro_use(2790)
            self.avx_or_general_bin_instr(self.table(mac, args), dst, left, ll, right, rl, lambda ix, lit, i: lit.limb_ones(i))
            return dst

    def or_(self, left, right):                     # :2799
        with self.F("or_", 2799):
            r = self.or3(left, right)
            self.push(r)
            return r

    def or3(self, pre_dst, pre_src, live=()):       # :2808
        with self.F("or_", 2808):
            if pre_dst.lit is not None:
                if pre_src.lit is not None:
                    return self.fold(pre_dst.value | pre_src.value)
                if pre_dst.lit.is_zero():
                    return pre_src
                if pre_dst.lit.is_max():
                    return self.fold(BV(W256, 256))
            elif pre_src.lit is not None:
                if pre_src.lit.is_zero():
                    return pre_dst
                if pre_src.lit.is_max():
                    return self.fold(BV(W256, 256))
            with self.reserv(pre_dst, pre_src):
                self.discharge_deferred_comparison()
            dst, left, ll, right, rl = self.get_avx_or_general_arguments_commutative(pre_dst, pre_src, live)
            mac, args = self.cpp.macro_use(2853)
            self.avx_or_general_bin_instr(self.table(mac, args), dst, left, ll, right, rl, lambda ix, lit, i: lit.limb_zero(i))
            return dst

    def xor_(self, left, right):                    # :2862
        with self.F("xor_", 2862):
            r = self.xor3(left, right)
            self.push(r)
            return r

    def xor3(self, pre_dst, pre_src, live=()):      # :2871
        with self.F("xor_", 2871):
            if pre_dst is pre_src:
                return self.fold(BV(0, 256))
            if pre_dst.lit is not None:
                if pre_src.lit is not None:
                    return self.fold(pre_dst.value ^ pre_src.value)
                if pre_dst.lit.is_zero():
                    return pre_src
            if pre_src.lit is not None and pre_src.lit.is_zero():
                return pre_dst
            with self.reserv(pre_dst, pre_src):
                self.discharge_deferred_comparison()
            dst, left, ll, right, rl = self.get_avx_or_general_arguments_commutative(pre_dst, pre_src, live)
            mac, args = self.cpp.macro_use(2903)
            self.avx_or_general_bin_instr(self.table(mac, args), dst, left, ll, right, rl, lambda ix, lit, i: lit.limb_zero(i))
            return dst

    def not_(self, elem):                           # :3065
        with self.F("not_", 3065):
            if elem.lit is not None:
                r = self.fold(~elem.value)
                self.push(r)
                return r
            with self.reserv(elem):
                self.discharge_deferred_comparison()
            left, right, loc = self.get_una_arguments(True, elem)
            if loc == "A":
                if self.st.has_free_avx_reg():
                    tmp = self.alloc_avx_reg()
                    if self.neg != "avxnotmask":
                        self.I(3085, Y(tmp.avx), Y(tmp.avx), Y(tmp.avx))
                    else:
                        self.cur.ch.append(("ins", "vpcmpeqd", 3085))
                    self.I(3086, Y(left.avx), Y(right.avx), Y(tmp.avx))
                    self.st.drop(tmp)
                else:
                    m = self.ro_const([M64] * 4, 32)
                    self.I(3091, Y(left.avx), Y(right.avx), m)
            else:
                assert left is right
                gpq = GPQ[left.greg]
                for i in range(4):
                    self.I(3099, gpq[i])
            self.push(left)
            return left

    # ================================================================== context readers
    def gas(self, remaining_base_gas):              # :3106
        with self.F("gas", 3106):
            self.discharge_deferred_comparison()
            d = self.alloc_general_reg()
            gpq = GPQ[d.greg]
            self.I(3112, gpq[0], Mem("CTX_gas_remaining", 0))
            if remaining_base_gas != 0:
                self.I(3116, gpq[0], remaining_base_gas)
            self.I(3118, R32(gpq[1]), R32(gpq[1]))
            self.I(3119, R32(gpq[2]), R32(gpq[2]))
            self.I(3120, R32(gpq[3]), R32(gpq[3]))
            self.push(d)
            return d

    def address(self):                              # :3125
        with self.F("address", 3125):
            return self.read_context_address("CTX_env_recipient")

    def caller(self):                               # :3131
        with self.F("caller", 3131):
            return self.read_context_address("CTX_env_sender")

    def callvalue(self):                            # :3137
        with self.F("callvalue", 3137):
            return self.read_context_word("CTX_env_value")

    def returndatasize(self):                       # :3152
        with self.F("returndatasize", 3152):
            return self.read_context_uint32_to_word("CTX_env_return_data_size")

    def read_context_address(self, region):         # :3907 (no deferred comparison: the else arm at :3923)
        with self.F("read_context_address", 3907):
            m = Mem(region, 0)
            d = self.alloc_general_reg()
            gpq = GPQ[d.greg]
            m = m.sized(4)
            self.I(3913, R32(gpq[2]), m)
            m = m.add(4).sized(8)
            self.I(3916, gpq[1], m)
            m = m.add(8)
            self.I(3918, gpq[0], m)
            self.I(3923, R32(gpq[3]), R32(gpq[3]))
            self.push(d)
            return d

    def read_context_word(self, region):            # :3953
        with self.F("read_context_word", 3953):
            d = self.read_mem_be(Mem(region, 0))
            self.push(d)
            return d

    def read_context_uint32_to_word(self, region):  # :3967
        with self.F("read_context_uint32_to_word", 3967):
            d = self.alloc_general_reg()
            gpq = GPQ[d.greg]
            self.I(3971, R32(gpq[0]), Mem(region, 0, 4))
            self.I(3978, R32(gpq[1]), R32(gpq[1]))
            self.I(3979, R32(gpq[2]), R32(gpq[2]))
            self.I(3980, R32(gpq[3]), R32(gpq[3]))
            self.push(d)
            return d

    # ================================================================== MLOAD / MSTORE
    def mload(self, offset):                        # :3345
        with self.F("mload", 3345):
            mem = self.touch_memory(offset, 32)
            self.st.drop(offset)        # the by-value parameter of touch_memory was the last reference
            if mem is not None:
                d = self.read_mem_be(mem)
                self.push(d)
                return d
            r = self.fold(BV(0, 256))   # push_literal(0) on the path that always errors
            self.push(r)
            return r

    def mstore(self, offset, value):                # :3362  (value is still on the stack during touch_memory)
        with self.F("mstore", 3362):
            was = value.on_stack
            value.on_stack = True
            mem = self.touch_memory(offset, 32)
            if offset is not value:
                self.st.drop(offset)
            value.on_stack = was        # stack_.pop()
            if mem is not None:
                self.mov_stack_elem_to_mem_be(value, mem)

    def is_bounded_by_bits(self, bits, e, skip, live=()):   # :6197  -> ("none",) | ("lit", int-term) | ("gpq", reg)
        with self.F("is_bounded_by_bits", 6197):
            assert bits < 32
            mask = (M64 << bits) & M64
            if e.lit is not None:
                # the literal's value is known to the compiler; the port is run on concrete literal offsets
                v = simplify(e.lit.value).as_long()
                if v >= 1 << bits:
                    self.I(6206, skip)
                    return ("none",)
                return ("lit", v)
            if e.greg is not None:
                gpq = GPQ[e.greg]
                if self.is_live(e, live):
                    self.I(6218, "rax", gpq[0])
                    self.I(6220, "rax", mask)
                    self.I(6225, "rax", gpq[1])
                    self.I(6226, "rax", gpq[2])
                    self.I(6227, "rax", gpq[3])
                    self.I(6228, skip)
                    return ("gpq", gpq[0])
                self.I(6231, "rax", gpq[0])
                self.I(6233, gpq[0], mask)
                self.I(6238, gpq[3], gpq[2])
                self.I(6239, gpq[1], gpq[0])
                self.I(6240, gpq[3], gpq[1])
                self.I(6241, skip)
                return ("gpq", "rax")
            if e.avx is not None:
                m256 = (W256 << bits) & W256
                self.I(6248, Y(e.avx), self.ro_const([(m256 >> (64 * i)) & M64 for i in range(4)], 32))
                self.I(6249, skip)
                self.I(6250, R32("rax"), Xm(e.avx))
                return ("gpq", "rax")
            mem = self.smem(e.soff)
            mem = mem.add(8)
            self.I(6258, "rax", mem)
            mem = mem.add(8)
            self.I(6260, "rax", mem)
            mem = mem.add(8)
            self.I(6262, "rax", mem)
            self.I(6263, skip)
            mem = mem.add(-24)
            self.I(6265, "rax", mem)
            self.I(6267, "rax", mask)
            self.I(6272, skip)
            return ("gpq", "rax")

    def touch_memory(self, offset, read_size, live=()):     # :6277
        with self.F("touch_memory", 6277):
            with self.reserv(offset):
                self.discharge_deferred_comparison()
            if offset.lit is None:
                if offset.tms >= read_size:
                    self.mov_stack_elem_low64_to_gpq(offset, "rax")
                    self.I(6305, "rax", Mem("CTX_memory_data", 0))
                    self.touch = dict(kind="cached", lit=None)
                    self.last_mem_base = self.m.get("rax")
                    return Mem("EVM", 0, 8, "rax", self.m.get("rax"))
                offset.tms = read_size
            after = self.label("after_increase")
            op = self.is_bounded_by_bits(OFFSET_BITS, offset, Label("Error"), live)
            # is_bounded_by_bits took its StackElemRef by value (std::move at :6317): unless the element is still
            # on the stack it dies here, before release_volatile_general_reg
            if not offset.on_stack:
                self.st.drop(offset)
            if op[0] == "none":
                self.touch = dict(kind="always-error")
                return None
            if op[0] == "lit":
                self.release_volatile_general_reg(live)
                self.spill_avx_reg_range(5)
                lit = op[1]
                read_end = lit + read_size
                self.I(6330, Mem("CTX_memory_size", 0, 4), read_end)
                self.I(6334, after)
                self.I(6335, "rdi", read_end)
            else:
                r = op[1]
                if r != "rax":
                    self.I(6341, "rax", r)
                self.release_volatile_general_reg(live)
                self.spill_avx_reg_range(5)
                self.I(6346, "rdi", self.m.get("rax") + read_size)
                self.I(6348, Mem("CTX_memory_size", 0, 4), R32("rdi"))
                self.I(6352, after)
            self.I(6362, "increase_memory_raw")
            self._increase_memory_effect()
            self.m.bind(after)
            if op[0] == "lit":
                self.I(6367, "rax", Mem("CTX_memory_data", 0))
                self.touch = dict(kind="checked", lit=op[1])
                self.last_mem_base = self.m.get("rax")
                return Mem("EVM", op[1], 8, "rax", self.m.get("rax"))
            self.I(6377, "rax", Mem("CTX_memory_data", 0))
            self.touch = dict(kind="checked", lit=None)
            self.last_mem_base = self.m.get("rax")
            return Mem("EVM", 0, 8, "rax", self.m.get("rax"))

    def _increase_memory_effect(self):
        """monad_vm_runtime_increase_memory_raw_* (runtime/context.S): reached only when the preceding `jae` is not
        taken.  Scratch: rdi, rsi, rcx, rdx, ymm5..ymm15.  Preserved: rax, rsp, rbp, rbx, r8..r15, ymm0..ymm4.
        It may move the memory (new data pointer) and grows memory.size.  Merged with the skipped path by `If`."""
        m = self.m
        mn, lbl, taken = m.branches[-1]
        assert mn == "jae"
        called = Not(taken)
        self.called_increase = called
        for r in ("rdi", "rsi", "rcx", "rdx"):
            m.reg[r] = If(called, fresh("scratch_" + r, 64), m.get(r))
        for i in range(5, len(self.st.a)):
            m.ymm[i] = If(called, fresh("scratch_ymm%d" % i, 256), m.yget(i))
        self.data_before = m.cell("CTX_memory_data", 0)
        self.data_after = fresh("memory_data_after_increase", 64)
        m.mem[("CTX_memory_data", 0)] = If(called, self.data_after, self.data_before)
        m.cf = m.zf = m.sf = m.of = None

    # ================================================================== binary operand preparation
    def order_index(self, e, live=()):              # :1781
        if e.greg is not None:
            lv = self.is_live(e, live)
            if e.lit is not None:
                if not lv:
                    return 2
                return 3 if (e.avx is not None or e.soff) else 5
            if not lv:
                return 0
            return 1 if (e.avx is not None or e.soff) else 4
        if e.lit is not None:
            return 9 if e.lit.bounded() else 6
        if e.soff:
            return 7
        return 8

    def prepare_general_dest_and_source(self, commutative, dst, src, live=()):  # :5643
        with self.F("prepare_general_dest_and_source", 5643), self.reserv(dst, src):
            if dst is src:
                if dst.greg is None:
                    self.mov_stack_elem_to_general_reg(dst)
                return dst, "G", src, "G"
            if commutative:
                if self.order_index(src, live) < self.order_index(dst, live):
                    dst, src = src, dst
            if dst.greg is None:
                if dst.lit is not None:
                    self.mov_literal_to_general_reg(dst)
                elif dst.soff:
                    self.mov_stack_offset_to_general_reg(dst)
                else:
                    self.mov_avx_reg_to_general_reg(dst)
            if src.greg is not None:
                return dst, "G", src, "G"
            if src.lit is not None and src.lit.bounded():
                return dst, "G", src, "L"
            if src.soff:
                return dst, "G", src, "S"
            if src.lit is not None:
                return dst, "G", src, "L"
            self.mov_avx_reg_to_stack_offset(src)
            return dst, "G", src, "S"

    def get_general_dest_and_source(self, commutative, dst_in, src_in, live=()):    # :5723
        with self.F("get_general_dest_and_source", 5723):
            dst, dl, src, sl = self.prepare_general_dest_and_source(commutative, dst_in, src_in, live)
            with self.reserv(dst, src):
                new_dst = self.release_general_reg_ref(dst, live)
                if dst is src:
                    return new_dst, dl, new_dst, sl
                return new_dst, dl, src, sl

    def get_operand(self, e, loc, always_add_literal=False):    # :5742
        if loc == "S":
            return ("mem", self.smem(e.soff))
        if loc == "G":
            return ("gpq", GPQ[e.greg])
        if loc == "L":
            if not always_add_literal and e.lit.bounded():
                # literal_to_imm256 :100 -- static_cast<int32_t>(limb), sign-extended by the instruction
                return ("imm", [SignExt(32, Extract(31, 0, l)) for l in e.lit.limbs])
            return ("mem", self.ro_literal(e.lit))
        return ("ymm", e.avx)

    def general_bin_instr(self, table, dst, dl, src, sl, is_no_operation):     # :5771
        with self.F("general_bin_instr", 5771):
            dk, dop = self.get_operand(dst, dl)
            sk, sop = self.get_operand(src, sl)
            assert sk != "ymm"
            ix = [0]

            def emit(line, d, s):
                self.I(line, d, s, table=table, ix=ix[0])
                ix[0] += 1

            def nop_predicate(instr_ix, i):
                if self.neg == "skipzero" and src.lit is not None and src.lit.limb_zero(i):
                    return True
                return is_no_operation(instr_ix, src.lit, i)

            def isnop(instr_ix, i):                 # the `isnop` lambda :5783
                if src.lit is not None:
                    return nop_predicate(instr_ix, i)
                return False

            if dk == "gpq":
                if sk == "gpq":
                    for i in range(4):
                        if not isnop(ix[0], i):
                            emit(5799, dop[i], sop[i])
                elif sk == "mem":
                    temp = sop
                    if src.lit is None:
                        for i in range(4):
                            emit(5807, dop[i], temp)
                            temp = temp.add(8)
                        return
                    for i in range(4):
                        if not nop_predicate(ix[0], i):
                            if src.lit.limb_bounded(i):
                                x = src.lit.limbs[i]
                                emit(5816, dop[i], SignExt(32, Extract(31, 0, x)))      # asmjit encodes x as imm32
                            else:
                                emit(5819, dop[i], temp)
                        temp = temp.add(8)
                else:
                    assert sk == "imm"
                    for i in range(4):
                        if not isnop(ix[0], i):
                            emit(5828, dop[i], sop[i])
            else:
                assert dk == "mem" and sk != "mem"
                temp = dop
                if sk == "gpq":
                    for i in range(4):
                        if not isnop(ix[0], i):
                            emit(5847, temp, sop[i])
                        temp = temp.add(8)
                else:
                    for i in range(4):
                        if not isnop(ix[0], i):
                            emit(5856, temp, sop[i])
                        temp = temp.add(8)

    def get_una_arguments(self, is_dst_mutated, dst, live=()):  # :5872
        with self.F("get_una_arguments", 5872), self.reserv(dst):
            assert dst.lit is None
            if dst.avx is None:
                if dst.greg is not None:
                    if not is_dst_mutated:
                        return dst, dst, "G"
                    n = self.release_general_reg_ref(dst, live)
                    return n, n, "G"
                if dst.mf == "Gpr":
                    self.mov_stack_offset_to_general_reg(dst)
                    if not is_dst_mutated:
                        return dst, dst, "G"
                    n = self.release_general_reg_ref(dst, live)
                    return n, n, "G"
                self.mov_stack_offset_to_avx_reg(dst)
            if not is_dst_mutated:
                return dst, dst, "A"
            if not self.is_live(dst, live):
                n = self.st.release_avx_reg(dst)
                return n, n, "A"
            n = self.alloc_avx_reg()
            return n, dst, "A"

    def prepare_avx_or_general_arguments_commutative(self, dst, src, live=()):  # :5917
        with self.F("prepare_avx_or_general_arguments_commutative", 5917), self.reserv(dst, src):
            if dst is src:
                if dst.avx is not None:
                    return dst, "A", src, "A"
                if dst.greg is not None:
                    return dst, "G", src, "G"
                if dst.lit is not None:
                    self.mov_literal_to_avx_reg(dst)
                    return dst, "A", src, "A"
                if dst.mf == "Gpr":
                    self.mov_stack_offset_to_general_reg(dst)
                    return dst, "G", src, "G"
                self.mov_stack_offset_to_avx_reg(dst)
                return dst, "A", src, "A"
            assert dst.lit is None or src.lit is None
            if dst.avx is not None and src.avx is not None:         # case 1
                return dst, "A", src, "A"
            if dst.avx is not None and src.lit is not None:         # case 2
                return dst, "A", src, "L"
            if dst.lit is not None and src.avx is not None:         # case 3
                return src, "A", dst, "L"
            if dst.avx is not None and src.soff:                    # case 4
                return dst, "A", src, "S"
            if dst.soff and src.avx is not None:                    # case 5
                return src, "A", dst, "S"
            if dst.lit is not None and src.soff:                    # case 6
                self.mov_literal_to_avx_reg(dst)
                return dst, "A", src, "S"
            if dst.soff and src.lit is not None:                    # case 7
                self.mov_literal_to_avx_reg(src)
                return src, "A", dst, "S"
            if dst.soff and src.soff:                               # case 8
                if dst.mf == "Gpr" or src.mf == "Gpr":
                    self.mov_stack_offset_to_general_reg(dst)
                    return dst, "G", src, "S"
                self.mov_stack_offset_to_avx_reg(dst)
                return dst, "A", src, "S"
            assert dst.greg is not None or src.greg is not None
            return self.prepare_general_dest_and_source(True, dst, src, live)

    def get_avx_or_general_arguments_commutative(self, dst_in, src_in, live=()):    # :6061
        with self.F("get_avx_or_general_arguments_commutative", 6061):
            dst, dl, src, sl = self.prepare_avx_or_general_arguments_commutative(dst_in, src_in, live)
            with self.reserv(dst, src):
                if dl == "G":
                    n = self.release_general_reg_ref(dst, live)
                    if dst is src:
                        return n, n, dl, n, sl
                    return n, n, dl, src, sl
                assert dl == "A"
                if self.is_live(dst, live):
                    if not self.is_live(src, live) and sl == "A":
                        n = self.st.release_avx_reg(src)
                        return n, dst, dl, n, sl
                    n = self.alloc_avx_reg()
                    return n, dst, dl, src, sl
                n = self.st.release_avx_reg(dst)
                if dst is src:
                    return n, n, dl, n, sl
                return n, n, dl, src, sl

    def avx_or_general_bin_instr(self, table, dst, left, ll, right, rl, is_no_operation):   # :6111
        with self.F("avx_or_general_bin_instr", 6111):
            if ll == "G":
                self.general_bin_instr(table, left, ll, right, rl, is_no_operation)
                return
            lk, lop = self.get_operand(left, ll)
            rk, rop = self.get_operand(right, rl, lk == "ymm")
            assert dst.avx is not None and lk == "ymm"
            if rk == "ymm":
                self.I(6131, Y(dst.avx), Y(lop), Y(rop), table=table, ix=0)
            else:
                assert rk == "mem"
                self.I(6138, Y(dst.avx), Y(lop), rop.sized(32), table=table, ix=0)

    # ================================================================== runtime calls
    def call_runtime_impl(self, rt):                # :3476
        with self.F("call_runtime_impl", 3476):
            self.discharge_deferred_comparison()
            self.spill_caller_save_regs(rt.spill_avx)
            for _ in range(rt.explicit_arg_count()):
                rt.pass_(rt.pop())
            rt.call_impl()


class _SwappedLit:
    """bswap(literal) computed by the compiler (:2363).  The swapped value is itself a literal whose limb classes
    are not those of the original; mov_literal_to_ymm is driven by the classes of the swapped value, which the
    caller supplies through `swapped_cls` when the literal is concrete, or over-approximated by the widest form."""

    def __init__(self, lit):
        self.value = simplify(bswap(lit.value))
        self.limbs = limbs(self.value)
        self.cons = []
        if all(is_bv_value(simplify(l)) for l in self.limbs):
            v = simplify(self.value).as_long()
            c = Lit("sw", value=v)
            self.cls = c.cls
        else:
            self.cls = None

    def is_zero(self):
        return self.cls == "ZZZZ"

    def is_max(self):
        return self.cls == "FFFF"

    def high_zero(self, k):
        return all(c == "Z" for c in self.cls[k:])

    def fits_u32(self):
        return self.high_zero(1) and self.cls[0] in "ZPV"


class _FoldedLit:
    def __init__(self, value):
        self.value = value
        self.cons = []
        self.cls = "folded"
        self.limbs = limbs(value)


class RuntimeCall:
    """Emitter::RuntimeImpl (:474-628) for one runtime function.  `sig` is the parameter list read from the C++
    declaration by rtsig.py; context / result / remaining-gas positions follow runtime/detail.hpp."""

    def __init__(self, em, sig, remaining_base_gas, spill_avx, stack_args, argtable):
        self.em, self.sig = em, sig
        self.remaining_base_gas, self.spill_avx = remaining_base_gas, spill_avx
        self.arg_count = len(sig["params"])
        self.context_arg, self.result_arg, self.remaining_gas_arg = sig["context_arg"], sig["result_arg"], sig["remaining_gas_arg"]
        self.explicit_args = []
        self.stack_args = list(stack_args)      # top of stack first
        self.argtable = argtable                # arg index -> ("reg", name) | ("stack", sp offset), from the C++ switch
        self.result = None
        self.result_alias = None                # driver hook: reuse this freed slot for the result

    def implicit_arg_count(self):               # :537
        return (self.context_arg is not None) + (self.result_arg is not None) + (self.remaining_gas_arg is not None)

    def explicit_arg_count(self):               # :543
        return self.arg_count - self.implicit_arg_count()

    def pop(self):
        e = self.stack_args.pop(0)
        e.on_stack = e.dup                      # still on the stack only if another index references it
        return e

    def pass_(self, e):                         # :474
        em = self.em
        with em.F("pass", 474):
            if not e.soff and e.lit is None:
                em.mov_stack_elem_to_stack_offset(e)
            self.explicit_args.append(e)

    def call_impl(self):                        # :483
        em = self.em
        with em.F("call_impl", 483):
            assert len(self.explicit_args) + self.implicit_arg_count() == self.arg_count
            a = 0
            order = list(self.explicit_args)
            if em.neg == "callswap" and len(order) >= 3:
                order[0], order[2] = order[2], order[0]
            for i in range(self.arg_count):
                if i in (self.context_arg, self.result_arg, self.remaining_gas_arg):
                    continue
                e = order[a]
                a += 1
                if e.soff:
                    self.mov_arg(i, ("mem", em.smem(e.soff)))
                else:
                    assert e.lit is not None
                    self.mov_arg(i, ("mem", em.ro_literal(e.lit)))
            # explicit_args_.clear(): elements no longer on the stack free their slots
            for e in self.explicit_args:
                em.st.drop(e)
            self.explicit_args = []
            if self.context_arg is not None:
                self.mov_arg(self.context_arg, ("gpq", "rbx"))
            if self.remaining_gas_arg is not None:
                self.mov_arg(self.remaining_gas_arg, ("imm", self.remaining_base_gas))
            if self.result_arg is not None:
                r = em.st.new()
                if self.result_alias is not None:
                    assert self.result_alias in em.st.freed_offsets, "slot is not free"
                    r.soff, r.mf = self.result_alias, "Gpr"
                else:
                    em.st.insert_stack_offset(r, "Gpr")
                self.mov_arg(self.result_arg, ("mem", em.smem(r.soff)))
                em.push(r)
                self.result = r
            if self.spill_avx:
                em.I(531)
            em.I(534, self.sig["name"])

    def mov_arg(self, i, arg):                  # :554
        em = self.em
        with em.F("mov_arg", 554):
            kind, where = self.argtable[i]
            if kind == "reg":
                self.mov_reg_arg(where, arg)
            else:
                self.mov_stack_arg(where, arg)

    def mov_reg_arg(self, reg, arg):            # :599
        em = self.em
        with em.F("mov_reg_arg", 599):
            if arg[0] == "gpq":
                em.I(604, reg, arg[1])
            elif arg[0] == "imm":
                em.I(605, reg, arg[1])
            else:
                em.I(606, reg, arg[1])

    def mov_stack_arg(self, sp_offset, arg):    # :611
        em = self.em
        with em.F("mov_stack_arg", 611):
            d = Mem("RSP", sp_offset)
            if arg[0] == "gpq":
                em.I(617, d, arg[1])
            elif arg[0] == "imm":
                em.I(620, d, arg[1])
            else:
                em.I(623, "rax", arg[1])
                em.I(624, d, "rax")


def default_cpp():
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "..", "src", "monad@2690448babbf", "category", "vm", "compiler", "ir", "x86", "emitter.cpp")
