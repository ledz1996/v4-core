"""Python port of the parts of category-labs/monad @ 2690448babbf
category/vm/compiler/ir/x86/emitter.cpp that lower the ledger sites of this unit:

  ADD/SUB  add#1 (2499), sub#1 (2456), get_general_dest_and_source (5723), prepare_general_dest_and_source (5643),
           general_bin_instr (5771)
  AND/OR/XOR and_#1 (2747), or_#1 (2808), xor_#1 (2871), prepare_avx_or_general_arguments_commutative (5917),
           get_avx_or_general_arguments_commutative (6061), avx_or_general_bin_instr (6111)
  NOT      not_ (3065), get_una_arguments (5872)
  SAR/SHL/SHR by literal: shift_by_literal (5169), shift_general_reg_or_stack_offset_by_literal (4944),
           shift_avx_reg_by_literal (5082)
  SIGNEXTEND by literal: signextend (2592), signextend_by_literal_ix (4660),
           signextend_general_reg_or_stack_offset_by_int8 (4555), signextend_avx_reg_by_int8 (4492)
  MLOAD/MSTORE value path: read_mem_be (2346), mov_mem_be_to_general_reg (2305), mov_mem_be_to_avx_reg (2340),
           bswap_to_ymm (2315), mov_stack_elem_to_mem_be (2360), mov_literal_to_mem (1870)
  moves    mov_literal_to_gpq256 (1950), mov_literal_to_ymm (2031), mov_mem_to_gpq256 (1970),
           mov_general_reg_to_gpq256 (1940), mov_general_reg_to_mem (1903), mov_avx_reg_to_stack_offset#1 (2195),
           mov_stack_offset_to_avx_reg (2180), mov_words_to_ymm (2061), mov_stack_elem_low64_to_gpq (2010)
  runtime-call ABI: RuntimeImpl::pass (474), call_impl (483), mov_arg (554), mov_reg_arg (599), mov_stack_arg (611)

Each assembler call is issued through `self.as_(fn, k)` where (fn, k) is the function and the ordinal of that
`as_.<mn>(` call in the C++ text; transcribe.py checks every (fn, k, mnemonic) against cppx.py's extraction.

Register allocation is modelled, not ported in full: three Gpq256 register groups (the table at 639, mutable,
because shift_general_reg_or_stack_offset_by_literal swaps entries), N AVX registers, stack offsets at
[rbp + 32*k].  alloc_* take the lowest free register or spill an unreserved one (its value is kept at a stack
offset).  Every proof also checks that every other element still on the virtual stack keeps its value in
every location it claims.

Faults (negative controls) are switched on by name in `faults`.
"""
from z3 import *
from x86m import Machine, Imm, M, Y, X, R, limbs, cat, M64

W = (1 << 256) - 1
GPQ = [["r12", "r13", "r14", "r15"], ["r8", "r9", "r10", "r11"], ["rcx", "rsi", "rdx", "rdi"]]
E = "Emitter::"

PORTED = [
    (E + "add", 1), (E + "sub", 1), (E + "and_", 1), (E + "or_", 1), (E + "xor_", 1), (E + "not_", 0),
    (E + "general_bin_instr", 0), (E + "avx_or_general_bin_instr", 0),
    (E + "shift_general_reg_or_stack_offset_by_literal", 0), (E + "shift_avx_reg_by_literal", 0),
    (E + "signextend_general_reg_or_stack_offset_by_int8", 0), (E + "signextend_avx_reg_by_int8", 0),
    (E + "mov_mem_be_to_general_reg", 0), (E + "bswap_to_ymm", 0), (E + "mov_stack_elem_to_mem_be", 0),
    (E + "mov_literal_to_mem", 0), (E + "mov_literal_to_ymm", 0), (E + "mov_literal_to_gpq256", 0),
    (E + "mov_general_reg_to_gpq256", 0), (E + "mov_mem_to_gpq256", 0), (E + "mov_general_reg_to_mem", 0),
    (E + "mov_avx_reg_to_stack_offset", 1), (E + "mov_stack_offset_to_avx_reg", 0), (E + "mov_words_to_ymm", 0),
    (E + "RuntimeImpl::call_impl", 0), (E + "RuntimeImpl::mov_reg_arg", 0), (E + "RuntimeImpl::mov_stack_arg", 0),
]
# functions in PORTED whose every assembler call must be reached by the transcription layouts; the
# exceptions are listed with the reason in transcribe.py (EXCLUDED).

# ---------------------------------------------------------------------------------------------- literals
# limb classes: Z 0, P 1..2^31-1, U 2^31..2^32-1, W 2^32..2^64-2^31-1, N 2^64-2^31..2^64-2, M 2^64-1
CLASSES = "ZPUWNM"
REP = dict(Z=0, P=0x1234, U=0x80000001, W=0x123456789a, N=M64 - 0x77, M=M64, B=M64 - 0x77, X=0x123456789a)
# coarser classes for ADD/SUB, whose lowering only asks `limb == 0` and `limb fits int32` (general_bin_instr,
# mov_literal_to_gpq256, literal folds): B = N u M (bounded negative), X = U u W (does not fit int32)
ARITH_CLASSES = "ZPBX"


def class_constraint(t, c):
    return {"Z": t == 0, "P": And(UGE(t, 1), ULE(t, (1 << 31) - 1)), "U": And(UGE(t, 1 << 31), ULE(t, (1 << 32) - 1)),
            "W": And(UGE(t, 1 << 32), ULE(t, M64 - (1 << 31))), "N": And(UGE(t, M64 - (1 << 31) + 1), ULE(t, M64 - 1)),
            "M": t == M64, "B": UGE(t, M64 - (1 << 31) + 1),
            "X": And(UGE(t, 1 << 31), ULE(t, M64 - (1 << 31)))}[c]


class Lit:
    """a literal: `rep` is the representative uint256 the emitter's branch decisions are taken on; `term` is the
    symbolic value every byte the emitter places in code or rodata carries.  `pattern` (limb 0 first) is the class
    of each limb; the proof constrains `term` to the pattern, and every decision the port takes is a function of
    the pattern only (checked: `decide` asserts it)."""

    def __init__(self, pattern, name):
        self.pattern = pattern
        self.rep = sum(REP[c] << (64 * i) for i, c in enumerate(pattern))
        self.term = BitVec(name, 256)
        self.cons = [class_constraint(Extract(64 * i + 63, 64 * i, self.term), c) for i, c in enumerate(pattern)]

    def limb(self, i):
        return Extract(64 * i + 63, 64 * i, self.term)

    def rlimb(self, i):
        return (self.rep >> (64 * i)) & M64


class ConstLit(Lit):
    def __init__(self, v):
        self.pattern = None
        self.rep = v & W
        self.term = BitVecVal(v & W, 256)
        self.cons = []


def bounded32(x):
    s = x - (1 << 64) if x >> 63 else x
    return -(1 << 31) <= s <= (1 << 31) - 1


class SymImm(Imm):
    """asmjit::Imm{static_cast<int32_t>(lit.value[i])} or Imm(uint64) of a symbolic literal limb"""

    def __init__(self, term, rep, int32=True):
        self.term, self.v, self.int32 = term, rep, int32

    def fits32(self):
        return bounded32(self.v)


# patch the machine so SymImm carries its symbolic limb
_old_val = Machine.val


def _val(self, op, size=64):
    if isinstance(op, SymImm):
        if op.int32:
            v = SignExt(32, Extract(31, 0, op.term))
        else:
            v = op.term
        return Extract(size - 1, 0, v) if size < 64 else v
    return _old_val(self, op, size)


Machine.val = _val
_old_mov = Machine.mov


def _mov(self, dst, src):
    if isinstance(src, SymImm) and not src.int32:
        self._ins("mov")
        self.setr(dst, src.term)
        return
    return _old_mov(self, dst, src)


Machine.mov = _mov


# ---------------------------------------------------------------------------------------------- elements
class Elem:
    n = 0

    def __init__(self, value, lit=None, name=None):
        Elem.n += 1
        self.id = Elem.n
        self.name = name or "e%d" % self.id
        self.value = value          # 256-bit term the element denotes
        self.lit = lit
        self.g = self.a = self.s = None
        self.moved_from = None      # PrevLoc of the stack offset: 'gpr' / 'avx' / None

    def literal(self):
        return self.lit

    def __repr__(self):
        locs = [k + "=" + str(v) for k, v in (("g", self.g), ("a", self.a), ("s", self.s)) if v is not None]
        return "%s(%s%s)" % (self.name, "lit," if self.lit is not None else "", ",".join(locs))


class Emu:
    def __init__(self, faults=(), n_avx=16, free_g=True, free_a=True):
        self.m = Machine(faults)
        self.faults = set(faults)
        self.G = [list(g) for g in GPQ]          # gpq256_regs_ (mutable)
        self.gslot = [None, None, None]
        self.aslot = [None] * n_avx
        self.reserved = set()
        self.stack = []                          # virtual stack (on_stack elements)
        self.next_off = 200
        self.rod = 0
        self.free_g, self.free_a = free_g, free_a
        self.deferred = False

    # ---- assembler access with citation
    def as_(self, fn, k, nth=0):
        self.m.cite = (E + fn, nth, k)
        return self.m

    # ---- locations
    def gpq(self, e):
        return self.G[e.g]

    def so_mem(self, off):
        return M("rbp", 32 * off, 8)

    def place(self, e, g=None, a=None, s=None):
        if g is not None:
            self.gslot[g] = e
            e.g = g
            for j in range(4):
                self.m.reg[self.G[g][j]] = Extract(64 * j + 63, 64 * j, e.value)
        if a is not None:
            self.aslot[a] = e
            e.a = a
            self.m.ymm[a] = e.value
        if s is not None:
            e.s = s
            self.m.store(self.so_mem(s), e.value, 32)
        return e

    def is_live(self, e, live=()):
        return any(x is e for x in self.stack) or any(x is e for x in live)

    def has_free_g(self):
        return self.free_g and None in self.gslot

    def has_free_a(self):
        return self.free_a and None in self.aslot

    # ---- allocator model
    def new_off(self):
        self.next_off += 1
        return self.next_off

    def insert_stack_offset(self, e, prev):
        e.s = self.new_off()
        e.moved_from = prev

    def _spill_g(self):
        for i, x in enumerate(self.gslot):
            if x is not None and x.id not in self.reserved:
                if x.s is None and x.a is None and x.lit is None:
                    self.mov_general_reg_to_stack_offset(x)
                x.g = None
                self.gslot[i] = None
                return i
        raise RuntimeError("no general register to spill")

    def alloc_general_reg(self):
        if self.has_free_g():
            i = self.gslot.index(None)
        else:
            i = self._spill_g()
        e = Elem(None, name="g%d" % i)
        e.g = i
        self.gslot[i] = e
        return e

    def _spill_a(self):
        for i, x in enumerate(self.aslot):
            if x is not None and x.id not in self.reserved:
                if x.s is None and x.g is None and x.lit is None:
                    self.mov_avx_reg_to_stack_offset(x)
                x.a = None
                self.aslot[i] = None
                return i
        raise RuntimeError("no avx register to spill")

    def alloc_avx_reg(self):
        if self.has_free_a():
            i = self.aslot.index(None)
        else:
            i = self._spill_a()
        e = Elem(None, name="a%d" % i)
        e.a = i
        self.aslot[i] = e
        return e

    def insert_general_reg(self, e):
        r = self.alloc_general_reg()
        i = r.g
        r.g = None
        e.g = i
        self.gslot[i] = e

    def insert_avx_reg(self, e):
        r = self.alloc_avx_reg()
        i = r.a
        r.a = None
        e.a = i
        self.aslot[i] = e

    def stack_release_general_reg(self, e):
        n = Elem(None, name="rel_g")
        n.g = e.g
        self.gslot[e.g] = n
        e.g = None
        return n

    def stack_release_avx_reg(self, e):
        n = Elem(None, name="rel_a")
        n.a = e.a
        self.aslot[e.a] = n
        e.a = None
        return n

    def reserve(self, *es):
        for e in es:
            self.reserved.add(e.id)

    # ---- moves (each a port of the named function)
    def mov_general_reg_to_mem(self, gi, mem):                  # 1903
        for j, r in enumerate(self.G[gi]):
            self.as_("mov_general_reg_to_mem", 0).mov(mem.add(8 * j), r)

    def mov_general_reg_to_stack_offset(self, e):               # 2216
        self.insert_stack_offset(e, "gpr")
        self.mov_general_reg_to_mem(e.g, self.so_mem(e.s))

    def mov_avx_reg_to_stack_offset(self, e):                   # 2195
        self.insert_stack_offset(e, "avx")
        self.as_("mov_avx_reg_to_stack_offset", 0, nth=1).vmovaps(self.so_mem(e.s), Y(e.a))

    def mov_stack_offset_to_avx_reg(self, e):                   # 2180
        self.reserve(e)
        self.insert_avx_reg(e)
        self.as_("mov_stack_offset_to_avx_reg", 0).vmovaps(Y(e.a), self.so_mem(e.s))

    def mov_mem_to_gpq256(self, mem, gpq):                       # 1970
        for i in range(4):
            self.as_("mov_mem_to_gpq256", 0).mov(gpq[i], mem)
            mem = mem.add(8)

    def mov_general_reg_to_gpq256(self, gi, gpq):               # 1940
        t = self.G[gi]
        if t is not gpq:
            for i in range(4):
                self.as_("mov_general_reg_to_gpq256", 0).mov(gpq[i], t[i])

    def mov_literal_to_gpq256(self, lit, gpq):                  # 1950
        if self.deferred:
            for i in range(4):
                self.as_("mov_literal_to_gpq256", 0).mov(gpq[i], SymImm(lit.limb(i), lit.rlimb(i), False))
        else:
            for i in range(4):
                r = gpq[i]
                if lit.rlimb(i) == 0 and "skip-zero-literal-limb" not in self.faults:
                    self.as_("mov_literal_to_gpq256", 1).xor_(R(r, 32), R(r, 32))
                elif lit.rlimb(i) == 0:
                    pass
                else:
                    self.as_("mov_literal_to_gpq256", 2).mov(r, SymImm(lit.limb(i), lit.rlimb(i), False))

    def rodata_add32(self, lit):
        self.rod += 1
        mem = M("rodata%d" % self.rod, 0, 8)
        self.m.store(mem, lit.term, 32)
        return mem

    def rodata_addn(self, term, nbytes):
        self.rod += 1
        mem = M("rodata%d" % self.rod, 0, nbytes)
        self.m.store(mem, Extract(8 * nbytes - 1, 0, term), nbytes)
        return mem

    def mov_literal_to_ymm(self, lit, y):                       # 2031
        v = lit.rep
        f = "mov_literal_to_ymm"
        if v == 0:
            self.as_(f, 0).vpxor(y, y, y)
        elif v == W:
            self.as_(f, 1).vpcmpeqd(y, y, y)
        elif v == W >> 128:
            self.as_(f, 2).vpcmpeqd(y.xmm(), y.xmm(), y.xmm())
        elif v <= 0xffffffff:
            self.as_(f, 3).vmovd(y.xmm(), self.rodata_addn(lit.term, 4))
        elif v <= M64:
            self.as_(f, 4).vmovq(y.xmm(), self.rodata_addn(lit.term, 8))
        elif (lit.rlimb(2) | lit.rlimb(3)) == 0:
            self.as_(f, 5).vmovups(y.xmm(), self.rodata_addn(lit.term, 16))
        else:
            self.as_(f, 6).vmovaps(y, self.rodata_add32(lit))

    def mov_literal_to_avx_reg(self, e):                        # 2173
        self.reserve(e)
        self.insert_avx_reg(e)
        self.mov_literal_to_ymm(e.lit, Y(e.a))

    def mov_literal_to_general_reg(self, e):                    # 2262
        self.reserve(e)
        self.insert_general_reg(e)
        self.mov_literal_to_gpq256(e.lit, self.G[e.g])

    def mov_stack_offset_to_general_reg(self, e):               # 2270
        self.reserve(e)
        self.insert_general_reg(e)
        self.mov_mem_to_gpq256(self.so_mem(e.s), self.G[e.g])

    def mov_avx_reg_to_general_reg(self, e):                    # 2255
        self.mov_avx_reg_to_stack_offset(e)
        self.mov_stack_offset_to_general_reg(e)

    def mov_stack_elem_to_general_reg(self, e):                 # 2090
        if e.g is not None:
            return
        if e.lit is not None:
            self.mov_literal_to_general_reg(e)
        elif e.s is not None:
            self.mov_stack_offset_to_general_reg(e)
        else:
            self.mov_avx_reg_to_general_reg(e)

    def mov_literal_to_stack_offset(self, e):                   # 2237 -> mov_literal_to_mem<true, true>
        self.insert_stack_offset(e, "avx")
        self.mov_literal_to_avx_reg(e)
        self.as_("mov_literal_to_mem", 0).vmovaps(self.so_mem(e.s), Y(e.a))

    def mov_stack_elem_to_stack_offset(self, e):                # 2125
        if e.s is not None:
            return
        if e.a is not None:
            self.mov_avx_reg_to_stack_offset(e)
        elif e.g is not None:
            self.mov_general_reg_to_stack_offset(e)
        else:
            self.mov_literal_to_stack_offset(e)

    # ---- operand access
    def get_operand(self, e, loc, always_add_literal=False):     # 5742
        if loc == "S":
            return ("mem", self.so_mem(e.s))
        if loc == "G":
            return ("gpq", self.G[e.g])
        if loc == "L":
            if not always_add_literal and all(bounded32(e.lit.rlimb(i)) for i in range(4)):
                return ("imm", [SymImm(e.lit.limb(i), e.lit.rlimb(i)) for i in range(4)])
            return ("mem", self.rodata_add32(e.lit))
        return ("ymm", Y(e.a))

    # ------------------------------------------------------------------ general_bin_instr (5771)
    def general_bin_instr(self, dst, dst_loc, src, src_loc, isnop0, tab):
        f = "general_bin_instr"
        dk, dop = self.get_operand(dst, dst_loc)
        sk, sop = self.get_operand(src, src_loc)
        assert sk != "ymm"
        ix = [0]

        def isnop(ins, i):
            if src.lit is not None:
                return isnop0(ins, src.lit.rlimb(i))
            return False

        def emit(k, table, a, b):
            mn = tab[table][ix[0]]
            self.as_(f, k)
            self.m.cite = (E + f, 0, k, table, ix[0])
            getattr(self.m, mn)(a, b)
            ix[0] += 1

        if dk == "gpq":
            if sk == "gpq":
                for i in range(4):
                    if not isnop(ix[0], i):
                        emit(0, "GG", dop[i], sop[i])
            elif sk == "mem":
                temp = sop
                if src.lit is None:
                    for i in range(4):
                        emit(1, "GM", dop[i], temp)
                        temp = temp.add(8)
                    return
                for i in range(4):
                    x = src.lit.rlimb(i)
                    skip = isnop0(ix[0], x)
                    if "skip-zero-literal-limb-mid" in self.faults and x == 0 and ix[0] > 0:
                        skip = True
                    if not skip:
                        if bounded32(x):
                            emit(2, "GI", dop[i], SymImm(src.lit.limb(i), x))
                        else:
                            emit(3, "GM", dop[i], temp)
                    temp = temp.add(8)
            else:
                for i in range(4):
                    skip = isnop(ix[0], i)
                    if "skip-zero-literal-limb-mid" in self.faults and src.lit.rlimb(i) == 0 and ix[0] > 0:
                        skip = True
                    if not skip:
                        emit(4, "GI", dop[i], sop[i])
        else:
            assert dk == "mem" and sk != "mem"
            temp = dop
            if sk == "gpq":
                for i in range(4):
                    if not isnop(ix[0], i):
                        emit(5, "MG", temp, sop[i])
                    temp = temp.add(8)
            else:
                for i in range(4):
                    if not isnop(ix[0], i):
                        emit(6, "MI", temp, sop[i])
                    temp = temp.add(8)
        assert ix[0] > 0

    # ------------------------------------------------------------------ preparation (general)
    def prepare_general_dest_and_source(self, commutative, dst, src, live, swap):   # 5643
        self.reserve(dst, src)
        if dst is src:
            if dst.g is None:
                self.mov_stack_elem_to_general_reg(dst)
            return dst, "G", src, "G"
        if commutative and swap:          # get_stack_elem_general_order_index ordering: both orders enumerated
            dst, src = src, dst
        if dst.g is None:
            if dst.lit is not None:
                self.mov_literal_to_general_reg(dst)
            elif dst.s is not None:
                self.mov_stack_offset_to_general_reg(dst)
            else:
                self.mov_avx_reg_to_general_reg(dst)
        if src.g is not None:
            return dst, "G", src, "G"
        if src.lit is not None and all(bounded32(src.lit.rlimb(i)) for i in range(4)):
            return dst, "G", src, "L"
        if src.s is not None:
            return dst, "G", src, "S"
        if src.lit is not None:
            return dst, "G", src, "L"
        self.mov_avx_reg_to_stack_offset(src)
        return dst, "G", src, "S"

    def release_general_reg(self, e, live):                     # 1161
        if self.is_live(e, live) and e.s is None and e.lit is None and e.a is None:
            if self.has_free_g():
                self.reserve(e)
                n = self.alloc_general_reg()
                self.mov_general_reg_to_gpq256(e.g, self.G[n.g])
                # stack_.swap_general_regs(elem, *new_elem): elem keeps its value in the new register
                e.g, n.g = n.g, e.g
                self.gslot[e.g], self.gslot[n.g] = e, n
                return n
            else:
                self.mov_general_reg_to_stack_offset(e)
        return self.stack_release_general_reg(e)

    def get_general_dest_and_source(self, commutative, dst, src, live, swap):   # 5723
        dst, dl, src, sl = self.prepare_general_dest_and_source(commutative, dst, src, live, swap)
        nd = self.release_general_reg(dst, live)
        if dst is src:
            return nd, dl, nd, sl
        return nd, dl, src, sl

    # ------------------------------------------------------------------ preparation (avx or general)
    def prepare_avx_or_general_arguments_commutative(self, dst, src, live, swap):   # 5917
        self.reserve(dst, src)
        if dst is src:
            if dst.a is not None:
                return dst, "A", src, "A"
            if dst.g is not None:
                return dst, "G", src, "G"
            if dst.lit is not None:
                self.mov_literal_to_avx_reg(dst)
                return dst, "A", src, "A"
            if dst.moved_from == "gpr":
                self.mov_stack_offset_to_general_reg(dst)
                return dst, "G", src, "G"
            self.mov_stack_offset_to_avx_reg(dst)
            return dst, "A", src, "A"
        assert dst.lit is None or src.lit is None
        if dst.a is not None and src.a is not None:
            return dst, "A", src, "A"
        if dst.a is not None and src.lit is not None:
            return dst, "A", src, "L"
        if dst.lit is not None and src.a is not None:
            return src, "A", dst, "L"
        if dst.a is not None and src.s is not None:
            return dst, "A", src, "S"
        if dst.s is not None and src.a is not None:
            return src, "A", dst, "S"
        if dst.lit is not None and src.s is not None:
            self.mov_literal_to_avx_reg(dst)
            return dst, "A", src, "S"
        if dst.s is not None and src.lit is not None:
            self.mov_literal_to_avx_reg(src)
            return src, "A", dst, "S"
        if dst.s is not None and src.s is not None:
            if dst.moved_from == "gpr" or src.moved_from == "gpr":
                self.mov_stack_offset_to_general_reg(dst)
                return dst, "G", src, "S"
            self.mov_stack_offset_to_avx_reg(dst)
            return dst, "A", src, "S"
        assert dst.g is not None or src.g is not None
        return self.prepare_general_dest_and_source(True, dst, src, live, swap)

    def get_avx_or_general_arguments_commutative(self, dst, src, live, swap):   # 6061
        dst, dl, src, sl = self.prepare_avx_or_general_arguments_commutative(dst, src, live, swap)
        if dl == "G":
            nd = self.release_general_reg(dst, live)
            if dst is src:
                return nd, nd, dl, nd, sl
            return nd, nd, dl, src, sl
        if self.is_live(dst, live):
            if not self.is_live(src, live) and sl == "A":
                n = self.stack_release_avx_reg(src)
                return n, dst, dl, n, sl
            n = self.alloc_avx_reg()
            return n, dst, dl, src, sl
        n = self.stack_release_avx_reg(dst)
        if dst is src:
            return n, n, dl, n, sl
        return n, n, dl, src, sl

    def avx_or_general_bin_instr(self, dst, left, ll, right, rl, isnop, tab):   # 6111
        f = "avx_or_general_bin_instr"
        if ll == "G":
            self.general_bin_instr(left, ll, right, rl, isnop, tab)
            return
        lk, lop = self.get_operand(left, ll)
        rk, rop = self.get_operand(right, rl, lk == "ymm")
        assert dst.a is not None and lk == "ymm"
        if rk == "ymm":
            self.as_(f, 0)
            self.m.cite = (E + f, 0, 0, "VV", 0)
            getattr(self.m, tab["VV"])(Y(dst.a), lop, rop)
        else:
            self.as_(f, 1)
            self.m.cite = (E + f, 0, 1, "VM", 0)
            getattr(self.m, tab["VM"])(Y(dst.a), lop, rop)

    # ------------------------------------------------------------------ ops
    def lit_elem(self, v):
        lit = ConstLit(v)
        return Elem(lit.term, lit)

    def op_add_sub(self, name, pre_dst, pre_src, live=(), swap=False):        # 2499 / 2456
        if name == "add":
            if pre_dst.lit is not None:
                if pre_src.lit is not None:
                    return self.lit_elem(pre_dst.lit.rep + pre_src.lit.rep), "fold"
                elif pre_dst.lit.rep == 0:
                    return pre_src, "identity"
            elif pre_src.lit is not None and pre_src.lit.rep == 0:
                return pre_dst, "identity"
        else:
            if pre_dst.lit is not None:
                if pre_src.lit is not None:
                    return self.lit_elem(pre_dst.lit.rep - pre_src.lit.rep), "fold"
            elif pre_src.lit is not None and pre_src.lit.rep == 0:
                return pre_dst, "identity"
        dst, dl, src, sl = self.get_general_dest_and_source(name == "add", pre_dst, pre_src, live, swap)
        tab = {"add": ("add", "adc"), "sub": ("sub", "sbb")}[name]
        tab = {k: [tab[0], tab[1], tab[1], tab[1]] for k in ("GG", "GM", "GI", "MG", "MI")}

        def nop(i, x):
            if "skip-all-zero-limbs" in self.faults:
                return x == 0
            return i == 0 and x == 0
        self.general_bin_instr(dst, dl, src, sl, nop, tab)
        return dst, "emit"

    def op_logic(self, name, pre_dst, pre_src, live=(), swap=False):           # 2747 / 2808 / 2871
        mx = W
        if name == "and_":
            if pre_dst.lit is not None:
                if pre_src.lit is not None:
                    return self.lit_elem(pre_dst.lit.rep & pre_src.lit.rep), "fold"
                if pre_dst.lit.rep == mx:
                    return pre_src, "identity"
                if pre_dst.lit.rep == 0:
                    return self.lit_elem(0), "fold"
            elif pre_src.lit is not None:
                if pre_src.lit.rep == mx:
                    return pre_dst, "identity"
                if pre_src.lit.rep == 0:
                    return self.lit_elem(0), "fold"
            nop = lambda i, x: x == M64
            v = "vpand"
        elif name == "or_":
            if pre_dst.lit is not None:
                if pre_src.lit is not None:
                    return self.lit_elem(pre_dst.lit.rep | pre_src.lit.rep), "fold"
                if pre_dst.lit.rep == 0:
                    return pre_src, "identity"
                if pre_dst.lit.rep == mx:
                    return self.lit_elem(mx), "fold"
            elif pre_src.lit is not None:
                if pre_src.lit.rep == 0:
                    return pre_dst, "identity"
                if pre_src.lit.rep == mx:
                    return self.lit_elem(mx), "fold"
            nop = lambda i, x: x == 0
            v = "vpor"
        else:
            if pre_dst is pre_src:
                return self.lit_elem(0), "fold"
            if pre_dst.lit is not None:
                if pre_src.lit is not None:
                    return self.lit_elem(pre_dst.lit.rep ^ pre_src.lit.rep), "fold"
                if not pre_dst.lit.rep:
                    return pre_src, "identity"
            if pre_src.lit is not None and not pre_src.lit.rep:
                return pre_dst, "identity"
            nop = lambda i, x: x == 0
            v = "vpxor"
        dst, left, ll, right, rl = self.get_avx_or_general_arguments_commutative(pre_dst, pre_src, live, swap)
        tab = {k: [name] * 4 for k in ("GG", "GM", "GI", "MG", "MI")}
        tab["VV"] = tab["VM"] = v
        self.avx_or_general_bin_instr(dst, left, ll, right, rl, nop, tab)
        return dst, "emit"

    def get_una_arguments(self, mutated, dst, live):            # 5872
        self.reserve(dst)
        if dst.a is None:
            if dst.g is not None:
                if not mutated:
                    return dst, dst, "G"
                n = self.release_general_reg(dst, live)
                return n, n, "G"
            if dst.moved_from == "gpr":
                self.mov_stack_offset_to_general_reg(dst)
                if not mutated:
                    return dst, dst, "G"
                n = self.release_general_reg(dst, live)
                return n, n, "G"
            self.mov_stack_offset_to_avx_reg(dst)
        if not mutated:
            return dst, dst, "A"
        if not self.is_live(dst, live):
            n = self.stack_release_avx_reg(dst)
            return n, n, "A"
        n = self.alloc_avx_reg()
        return n, dst, "A"

    def op_not(self, elem):                                     # 3065
        f = "not_"
        if elem.lit is not None:
            return self.lit_elem(W ^ elem.lit.rep), "fold"
        left, right, loc = self.get_una_arguments(True, elem, ())
        if loc == "A":
            yl, yr = Y(left.a), Y(right.a)
            if self.has_free_a():
                tmp = self.alloc_avx_reg()
                yt = Y(tmp.a)
                if "avx-not-nomask" not in self.faults:
                    self.as_(f, 0).vpcmpeqd(yt, yt, yt)
                self.as_(f, 1).vpxor(yl, yr, yt)
                self.aslot[tmp.a] = None
            else:
                m = self.rodata_add32(ConstLit(W))
                self.as_(f, 2).vpxor(yl, yr, m)
        else:
            gpq = self.G[left.g]
            for i in range(4):
                self.as_(f, 3).not_(gpq[i])
        return left, "emit"

    # ------------------------------------------------------------------ shifts by literal
    def shift_by_literal(self, kind, shift_lit, value, live=()):    # 5169
        shift = shift_lit & 0xffffffff
        if shift_lit >= 256:
            if kind in ("SHL", "SHR"):
                return self.lit_elem(0), "fold"
            shift = 256
        elif shift_lit == 0:
            return value, "identity"
        if value.a is not None:
            return self.shift_avx_reg_by_literal(kind, shift, value), "emit"
        return self.shift_general_reg_or_stack_offset_by_literal(kind, shift, value, live), "emit"

    def alloc_or_release_general_reg(self, e, live):             # 1206
        if self.is_live(e, live):
            if self.has_free_g() or (e.s is None and e.a is None and e.lit is None):
                self.reserve(e)
                return self.alloc_general_reg()
        return self.stack_release_general_reg(e)

    def shift_general_reg_or_stack_offset_by_literal(self, kind, shift, value, live):   # 4944
        f = "shift_general_reg_or_stack_offset_by_literal"
        dword_shift = shift >> 6
        bit_shift = shift & 63
        if value.g is not None:
            vgi = value.g
            value_gpq = self.G[vgi]
            value_op = ("gpq", value_gpq)
            dst = self.alloc_or_release_general_reg(value, live)
        else:
            value_op = ("mem", self.so_mem(value.s))
            dst = self.alloc_general_reg()
        dst_gpq = self.G[dst.g]
        A = lambda k: self.as_(f, k)
        sar_fill = Imm(63)
        if "sar-fill-62" in self.faults:
            sar_fill = Imm(62)
        if shift == 256:
            assert kind == "SAR"
            if value_op[0] == "gpq":
                if dst_gpq is not value_op[1]:
                    A(0).mov(dst_gpq[3], value_op[1][3])
            else:
                A(1).mov(dst_gpq[3], value_op[1].add(24))
            A(2).sar(dst_gpq[3], sar_fill)
            A(3).mov(dst_gpq[0], dst_gpq[3])
            A(4).mov(dst_gpq[1], dst_gpq[3])
            A(5).mov(dst_gpq[2], dst_gpq[3])
            return dst
        if value_op[0] == "gpq":
            vg = value_op[1]
            if kind == "SAR" and dword_shift != 0:
                fill_src = vg[3] if "sar-fill-wrong-limb" not in self.faults else vg[2]
                A(6).mov("rax", fill_src)
                A(7).sar("rax", sar_fill)
            if dst_gpq is vg:
                for i in range(4 - dword_shift):
                    if kind == "SHL":
                        dst_gpq[3 - i], dst_gpq[3 - dword_shift - i] = dst_gpq[3 - dword_shift - i], dst_gpq[3 - i]
                    else:
                        dst_gpq[i], dst_gpq[dword_shift + i] = dst_gpq[dword_shift + i], dst_gpq[i]
            else:
                for i in range(4 - dword_shift):
                    if kind == "SHL":
                        A(8).mov(dst_gpq[3 - i], vg[3 - dword_shift - i])
                    else:
                        A(9).mov(dst_gpq[i], vg[dword_shift + i])
        else:
            vm = value_op[1]
            if kind == "SAR" and dword_shift != 0:
                A(10).mov("rax", vm.add(24 if "sar-fill-wrong-limb" not in self.faults else 16))
                A(11).sar("rax", sar_fill)
            for i in range(4 - dword_shift):
                if kind == "SHL":
                    A(12).mov(dst_gpq[3 - i], vm.add((3 - dword_shift - i) << 3))
                else:
                    A(13).mov(dst_gpq[i], vm.add((dword_shift + i) << 3))
        for i in range(4 - dword_shift, 4):
            if kind == "SHL":
                A(14).xor_(R(dst_gpq[3 - i], 32), R(dst_gpq[3 - i], 32))
            elif kind == "SHR":
                A(15).xor_(R(dst_gpq[i], 32), R(dst_gpq[i], 32))
            else:
                A(16).mov(dst_gpq[i], "rax")
        if bit_shift != 0:
            for i in range(3 - dword_shift):
                if kind == "SHL":
                    A(17).shld(dst_gpq[3 - i], dst_gpq[3 - i - 1], Imm(bit_shift))
                else:
                    A(18).shrd(dst_gpq[i], dst_gpq[i + 1], Imm(bit_shift))
            if kind == "SHL":
                A(19).shl(dst_gpq[dword_shift], Imm(bit_shift))
            elif kind == "SHR":
                A(20).shr(dst_gpq[3 - dword_shift], Imm(bit_shift))
            elif dword_shift == 0:
                A(21).sar(dst_gpq[3], Imm(bit_shift))
            else:
                A(22).shrd(dst_gpq[3 - dword_shift], "rax", Imm(bit_shift))
        return dst

    def shift_avx_reg_by_literal(self, kind, shift, value):     # 5082
        f = "shift_avx_reg_by_literal"
        A = lambda k: self.as_(f, k)
        dword_shift = shift >> 6
        bit_shift = shift & 63
        self.reserve(value)
        inp = Y(value.a)
        result = self.alloc_avx_reg()
        self.reserve(result)
        out = Y(result.a)
        if shift == 256:
            A(0).vpxor(out, out, out)
            A(1).vpcmpgtq(out, out, inp)
            A(2).vpermq(out, out, 0xff)
            return result
        t1 = self.alloc_avx_reg()
        self.reserve(t1)
        tmp1 = Y(t1.a)
        z = self.alloc_avx_reg()
        self.reserve(z)
        zero = Y(z.a)
        A(3).vpxor(zero, zero, zero)
        if kind == "SHL":
            perm1 = (0b11100100 << dword_shift * 2) & 0xff
            mask1 = (0xff << dword_shift * 2) & 0xff
            A(4).vpermq(out, inp, perm1)
            A(5).vblendps(out, zero, out, mask1)
            A(6).vpsllq(out, out, bit_shift)
            if dword_shift < 3:
                perm2 = (perm1 << 2) & 0xff
                mask2 = (mask1 << 2) & 0xff
                A(7).vpermq(tmp1, inp, perm2)
                A(8).vblendps(tmp1, zero, tmp1, mask2)
                A(9).vpsrlq(tmp1, tmp1, 64 - bit_shift)
                A(10).vpor(out, out, tmp1)
        else:
            perm1 = (0b11100100 >> dword_shift * 2) & 0xff
            mask1 = (0xff >> dword_shift * 2) & 0xff
            A(11).vpermq(out, inp, perm1)
            A(12).vblendps(out, zero, out, mask1)
            A(13).vpsrlq(out, out, bit_shift)
            mask2 = (mask1 >> 2) & 0xff
            if dword_shift < 3:
                perm2 = (perm1 >> 2) & 0xff
                A(14).vpermq(tmp1, inp, perm2)
                A(15).vblendps(tmp1, zero, tmp1, mask2)
                A(16).vpsllq(tmp1, tmp1, 64 - bit_shift)
                A(17).vpor(out, out, tmp1)
            if kind == "SAR":
                t2 = self.alloc_avx_reg()
                tmp2 = Y(t2.a)
                A(18).vpcmpgtq(tmp1, zero, inp)
                A(19).vpermq(tmp1, tmp1, 0xff if "sar-fill-wrong-limb" not in self.faults else 0xaa)
                if dword_shift < 3:
                    A(20).vblendps(tmp2, tmp1, zero, mask2)
                    A(21).vpsllq(tmp2, tmp2, 64 - bit_shift)
                else:
                    A(22).vpsllq(tmp2, tmp1, 64 - bit_shift)
                A(23).vblendps(tmp1, tmp1, zero, mask1)
                A(24).vpor(tmp1, tmp2, tmp1)
                A(25).vpor(out, out, tmp1)
                self.aslot[t2.a] = None
        self.aslot[t1.a] = None
        self.aslot[z.a] = None
        return result

    # ------------------------------------------------------------------ signextend by literal
    def op_signextend(self, ix_lit, src, live=()):              # 2592 + 4660
        if src.lit is not None:
            return None, "fold"
        if ix_lit >= 31:
            return src, "identity"
        ix = ix_lit
        if "signextend-ix-off-by-one" in self.faults:
            ix = ix + 1 if ix < 30 else ix
        if src.a is not None:
            return self.signextend_avx_reg_by_int8(ix, src), "emit"
        return self.signextend_general_reg_or_stack_offset_by_int8(ix, src, live), "emit"

    def signextend_general_reg_or_stack_offset_by_int8(self, ix, src, live):    # 4555
        f = "signextend_general_reg_or_stack_offset_by_int8"
        A = lambda k: self.as_(f, k)
        sri, sro = ix // 8, ix % 8
        if src.g is not None:
            src_gpq = self.G[src.g]
            src_sign = src_gpq[sri]
            dst = self.alloc_or_release_general_reg(src, live)
            self.reserve(dst)
            dst_gpq = self.G[dst.g]
            dsr = dst_gpq[sri]
            if src_gpq is not dst_gpq:
                for i in range(sri):
                    A(0).mov(dst_gpq[i], src_gpq[i])
            if sro == 0:
                A(1).movsx(dsr, R(src_sign, 8), 8)
            elif sro == 1:
                A(2).movsx(dsr, R(src_sign, 16), 16)
            elif sro == 3:
                A(3).movsx(dsr, R(src_sign, 32), 32)
            elif sro == 7:
                if src_gpq is not dst_gpq:
                    A(4).mov(dsr, src_sign)
            else:
                if src_gpq is not dst_gpq:
                    A(5).mov(dsr, src_sign)
                A(6).shl(dsr, Imm((7 - sro) * 8))
                A(7).sar(dsr, Imm((7 - sro) * 8))
        else:
            mem = self.so_mem(src.s)
            dst = self.alloc_general_reg()
            self.reserve(dst)
            dst_gpq = self.G[dst.g]
            dsr = dst_gpq[sri]
            for i in range(sri):
                A(8).mov(dst_gpq[i], mem)
                mem = mem.add(8)
            if sro == 0:
                A(9).movsx(dsr, mem.sized(1), 8)
            elif sro == 1:
                A(10).movsx(dsr, mem.sized(2), 16)
            elif sro == 3:
                A(11).movsx(dsr, mem.sized(4), 32)
            elif sro == 7:
                A(12).mov(dsr, mem)
            else:
                A(13).mov(dsr, mem)
                A(14).shl(dsr, Imm((7 - sro) * 8))
                A(15).sar(dsr, Imm((7 - sro) * 8))
        reg_ix = sri + 1
        if reg_ix < 4:
            ones = dst_gpq[reg_ix]
            A(16).mov(ones, dsr)
            A(17).sar(ones, Imm(63))
            reg_ix += 1
            while reg_ix < 4:
                A(18).mov(dst_gpq[reg_ix], ones)
                reg_ix += 1
        return dst

    def signextend_avx_reg_by_int8(self, ix, src):              # 4492
        f = "signextend_avx_reg_by_int8"
        A = lambda k: self.as_(f, k)
        self.reserve(src)
        dst = self.alloc_avx_reg()
        self.reserve(dst)
        tmp = self.alloc_avx_reg()
        self.reserve(tmp)
        sy, dy, ty = Y(src.a), Y(dst.a), Y(tmp.a)
        shuf = bytearray(b"\xff" * 32)
        for b in range(ix + 1, 32):
            shuf[b] = ix
        lit = ConstLit(int.from_bytes(bytes(shuf), "little"))
        A(0).vmovaps(ty, self.rodata_add32(lit))
        if ix >= 16:
            A(1).vpshufb(dy, sy, ty)
        else:
            A(2).vperm2i128(dy, sy, sy, 0)
            A(3).vpshufb(dy, dy, ty)
        A(4).vpsraw(dy, dy, 15)
        A(5).vpblendvb(dy, dy, sy, ty)
        self.aslot[tmp.a] = None
        return dst

    # ------------------------------------------------------------------ memory value path (MLOAD / MSTORE)
    def mov_mem_be_to_general_reg(self, m, e):                  # 2305
        gpq = self.G[e.g]
        for i in range(4):
            tgt = gpq[3 - i] if "mload-limb-order" not in self.faults else gpq[i]
            self.as_("mov_mem_be_to_general_reg", 0).movbe(tgt, m)
            m = m.add(8)

    def bswap_to_ymm(self, src, dst):                           # 2315
        f = "bswap_to_ymm"
        if isinstance(src, Y):
            self.as_(f, 0).vpermq(dst, src, 27)
        else:
            self.as_(f, 1).vpermq(dst, src, 27)
        t = ConstLit((0x0001020304050607) | (0x08090a0b0c0d0e0f << 64) | (0x0001020304050607 << 128) | (0x08090a0b0c0d0e0f << 192))
        if "bswap-table" in self.faults:
            t = ConstLit((0x0001020304050607) | (0x08090a0b0c0d0e0f << 64) | (0x0001020304050607 << 128) | (0x08090a0b0c0d0e0e << 192))
        self.as_(f, 2).vpshufb(dst, dst, self.rodata_add32(t))

    def read_mem_be(self, m):                                   # 2346
        if self.has_free_g():
            dst = self.alloc_general_reg()
            self.mov_mem_be_to_general_reg(m, dst)
            return dst
        dst = self.alloc_avx_reg()
        self.bswap_to_ymm(m, Y(dst.a))
        return dst

    def mov_stack_elem_to_mem_be(self, e, m):                   # 2360
        f = "mov_stack_elem_to_mem_be"
        if e.lit is not None:
            # bswap(literal) computed by the compiler; mov_literal_to_mem<false>: fresh avx reg, vmovups
            bl = BswapLit(e.lit)
            t = self.alloc_avx_reg()
            self.mov_literal_to_ymm(bl, Y(t.a))
            self.as_("mov_literal_to_mem", 1).vmovups(m.sized(32), Y(t.a))
            self.aslot[t.a] = None
        elif e.g is not None:
            gpq = self.G[e.g]
            for i in range(4):
                self.as_(f, 0).movbe(m, gpq[3 - i])
                m = m.add(8)
        else:
            self.reserve(e)
            t = self.alloc_avx_reg()
            y = Y(t.a)
            if e.a is not None:
                self.bswap_to_ymm(Y(e.a), y)
            else:
                self.bswap_to_ymm(self.so_mem(e.s).sized(32), y)
            self.as_(f, 1).vmovups(m.sized(32), y)
            self.aslot[t.a] = None


class BswapLit(Lit):
    """the literal bswap(x) the compiler computes for a literal MSTORE value; its byte pattern decides
    mov_literal_to_ymm's branch, so the proof enumerates patterns of the swapped value directly."""

    def __init__(self, lit):
        self.pattern = None
        self.rep = int.from_bytes(lit.rep.to_bytes(32, "big"), "little")
        self.term = Concat(*[Extract(8 * i + 7, 8 * i, lit.term) for i in range(32)])
        self.cons = []


# ---------------------------------------------------------------------------------------------- runtime-call ABI
ARG_REGS = ["rdi", "rsi", "rdx", "rcx", "r8", "r9"]
SP_OFFSET_ARG = [0, 8, 16, 24, 32, 40]              # emitter.cpp:82-87

# runtime signatures (parameter kinds in order): ctx = Context *, res = uint256_t *, in = uint256_t const *,
# gas = int64_t remaining_block_base_gas.  Sources: storage.hpp:27-59, call.hpp:26-31, keccak.hpp:28-30.
SIGS = {
    "tload": ["ctx", "res", "in"],
    "tstore": ["ctx", "in", "in"],
    "sload": ["ctx", "res", "in"],
    "sstore": ["ctx", "in", "in", "gas"],
    "call": ["ctx", "res", "in", "in", "in", "in", "in", "in", "in", "gas"],
    "sha3": ["ctx", "res", "in", "in"],
}


def _abi_methods():
    def spill_caller_save_regs(self, spill_avx):                # 1073
        # spill_all_caller_save_general_regs (1084) over virtual_stack.cpp:654 (registers 1..2)
        for i in (1, 2):
            e = self.gslot[i]
            if e is None:
                continue
            gi = e.g
            e.g = None
            self.gslot[i] = None
            if e.s is None and e.a is None and e.lit is None:
                self.insert_stack_offset(e, "gpr")
                m = self.so_mem(e.s)
                for j in range(4):
                    self.as_("spill_all_caller_save_general_regs", 0).mov(m, self.G[gi][j])
                    m = m.add(8)
        if spill_avx:                                           # spill_avx_reg_range(0), virtual_stack.cpp:684
            for i in range(len(self.aslot)):
                e = self.aslot[i]
                if e is None:
                    continue
                ai = e.a
                e.a = None
                self.aslot[i] = None
                if e.s is None and e.g is None and e.lit is None:
                    self.insert_stack_offset(e, "avx")
                    self.as_("spill_avx_reg_range", 0).vmovaps(self.so_mem(e.s), Y(ai))

    def rt_pass(self, e):                                       # 474
        if e.s is None and e.lit is None:
            self.mov_stack_elem_to_stack_offset(e)
        self.explicit_args.append(e)

    def mov_arg(self, i, arg):                                  # 554
        if i < 6:
            self.mov_reg_arg(ARG_REGS[i], arg)
        else:
            self.mov_stack_arg(SP_OFFSET_ARG[i - 6], arg)

    def mov_reg_arg(self, reg, arg):                            # 599
        f = "RuntimeImpl::mov_reg_arg"
        if isinstance(arg, str):
            self.as_(f, 0).mov(reg, arg)
        elif isinstance(arg, Imm):
            self.as_(f, 1).mov(reg, arg)
        else:
            self.as_(f, 2).lea(reg, arg)

    def mov_stack_arg(self, off, arg):                          # 611
        f = "RuntimeImpl::mov_stack_arg"
        dst = M("rsp", off, 8)
        if isinstance(arg, str):
            self.as_(f, 0).mov(dst, arg)
        elif isinstance(arg, Imm):
            self.as_(f, 1).mov(dst, arg)
        else:
            self.as_(f, 2).lea("rax", arg)
            self.as_(f, 3).mov(dst, "rax")

    def call_runtime(self, name, remaining_base_gas=0):        # call_runtime_impl (3476) + call_impl (483)
        sig = SIGS[name]
        if "call-gas-value-swap" in self.faults and name == "call":
            sig = list(sig)
        self.spill_caller_save_regs(True)
        n = sum(1 for k in sig if k == "in")
        self.explicit_args = []
        for _ in range(n):
            self.rt_pass(self.stack.pop())
        args = list(self.explicit_args)
        if "call-gas-value-swap" in self.faults and name == "call":
            args[0], args[2] = args[2], args[0]
        a = 0
        for i, k in enumerate(sig):
            if k in ("ctx", "res", "gas"):
                continue
            e = args[a]
            a += 1
            if e.s is not None:
                self.mov_arg(i, self.so_mem(e.s))
            else:
                self.mov_arg(i, self.rodata_add32(e.lit))
        self.explicit_args = []
        if "ctx" in sig:
            self.mov_arg(sig.index("ctx"), "rbx")
        if "gas" in sig:
            self.mov_arg(sig.index("gas"), Imm(remaining_base_gas))
        result = None
        if "res" in sig:
            result = Elem(BitVec("runtime_result_%s" % name, 256), None, "result")
            result.s = self.new_off()
            result.moved_from = "gpr"
            self.mov_arg(sig.index("res"), self.so_mem(result.s))
            self.stack.append(result)
        self.as_("RuntimeImpl::call_impl", 0).vzeroupper()
        self.as_("RuntimeImpl::call_impl", 1).call("rodata_fn")
        return result, args

    for fn in (spill_caller_save_regs, rt_pass, mov_arg, mov_reg_arg, mov_stack_arg, call_runtime):
        setattr(Emu, fn.__name__, fn)


_abi_methods()
PORTED += [(E + "spill_all_caller_save_general_regs", 0), (E + "spill_avx_reg_range", 0)]
PORTED.remove((E + "mov_words_to_ymm", 0))


# ---------------------------------------------------------------------------------------------- memory offsets
def _is_bounded_by_bits(self, elem, bits, live=()):              # 6197
    f = "is_bounded_by_bits"
    A = lambda k: self.as_(f, k)
    if elem.lit is not None:
        if elem.lit.rep >= 1 << bits:
            A(0).jmp("skip")
            return None
        return ("lit", elem.lit.rep)
    mask = (M64 << bits) & M64
    if "bound-mask-off-by-one" in self.faults:
        mask = (M64 << (bits + 1)) & M64
    if elem.g is not None:
        gpq = self.G[elem.g]
        if self.is_live(elem, live):
            A(1).mov("rax", gpq[0])
            if bits < 32:
                A(2).and_("rax", Imm(mask))
            else:
                A(3).and_("rax", self.rodata_addn(BitVecVal(mask, 256), 8))
            A(4).or_("rax", gpq[1])
            A(5).or_("rax", gpq[2])
            A(6).or_("rax", gpq[3])
            A(7).jnz("skip")
            return ("reg", gpq[0])
        A(8).mov("rax", gpq[0])
        if bits < 32:
            A(9).and_(gpq[0], Imm(mask))
        else:
            A(10).and_(gpq[0], self.rodata_addn(BitVecVal(mask, 256), 8))
        A(11).or_(gpq[3], gpq[2])
        A(12).or_(gpq[1], gpq[0])
        A(13).or_(gpq[3], gpq[1])
        A(14).jnz("skip")
        return ("reg", "rax")
    if elem.a is not None:
        y = Y(elem.a)
        m = self.rodata_add32(ConstLit((W << bits) & W))
        A(15).vptest(y, m)
        A(16).jnz("skip")
        self.m.cite = (E + f, 0, 17)
        self.m.vmovd_to_gpr("rax", y)
        self.m.trace[-1] = ("vmovd", self.m.cite)
        return ("reg", "rax")
    mem = self.so_mem(elem.s).add(8)
    A(18).mov("rax", mem)
    mem = mem.add(8)
    A(19).or_("rax", mem)
    mem = mem.add(8)
    A(20).or_("rax", mem)
    A(21).jnz("skip")
    mem = mem.add(-24)
    A(22).mov("rax", mem)
    if bits < 32:
        A(23).test("rax", Imm(mask))
    else:
        A(24).test(self.rodata_addn(BitVecVal(mask, 256), 8), "rax")
    A(25).jnz("skip")
    return ("reg", "rax")


Emu.is_bounded_by_bits = _is_bounded_by_bits
PORTED.append((E + "is_bounded_by_bits", 0))
