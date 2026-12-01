"""z3 port of the comparison lowering of the Monad x86 emitter
(category-labs/monad @ 2690448babbf78f664611aa7c4382446ad1a174e, category/vm/compiler/ir/x86/emitter.cpp).

Ported statement by statement (line numbers of emitter.cpp in the comments):
  lt()/gt()/slt()/sgt() wrappers :2415-2444      lt(pre_dst, pre_src) :4008      slt(pre_dst, pre_src) :4054
  eq() :2912     iszero(elem) :2974     issigned :3030     jumpi_comparison (generic condition) :3767
  prepare_general_dest_and_source :5643   get_general_dest_and_source :5723   release_general_reg :1161
  general_bin_instr :5771    get_una_arguments :5872    prepare_avx_or_general_arguments_commutative :5917
  get_avx_or_general_arguments_commutative :6061    avx_or_general_bin_instr :6111
  get_stack_elem_general_order_index :1781    discharge_deferred_comparison(elem, comp) :1728
  conditional_jmp :3730   negate_comparison virtual_stack.hpp:100

For every operand layout (each operand in any non-empty subset of {general register, stack offset, AVX register,
literal}, on the stack or dead, with or without a free general register, every limb class of a literal:
zero / non-zero sign-extended imm32 / wider) z3 proves

    jcc(comparison) taken   <=>   EVM predicate            (fused compare-and-jump path)
    setcc -> movzx -> vmovd value == (predicate ? 1 : 0)   (materialised path)
    and both again for the negated element (ISZERO folded onto a deferred comparison)

usage: python3 -I z3_cmp.py [--negctl NAME] [--quick]
negative controls (each must report at least one SAT):
  signed      lt() pushes Less instead of Below                      (signed swapped for unsigned)
  unsigned    slt() pushes Below instead of Less
  swapped     gt() calls lt(left, right) instead of lt(right, left)   (operands swapped)
  droplimb    the limb-2 instruction of the cmp/sbb chain is not emitted
  skipcarry   a zero literal limb is skipped after the chain has started (borrow lost)
  imm32       a literal limb wider than imm32 is passed as a sign-extended imm32
  eqlimb      eq(): the or-reduction leaves out limb 3
  zfabove     lt() pushes Above/BelowEqual-style ZF-reading codes (ZF of the last limb only)
  nonegate    ISZERO on a deferred comparison returns the same polarity
"""
import sys, time, itertools, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # -I drops the script directory
from z3 import *
from x86sym import X86, Mem, R32, limbs, cat, M64

NEG = None
if "--negctl" in sys.argv:
    NEG = sys.argv[sys.argv.index("--negctl") + 1]
QUICK = "--quick" in sys.argv

GPQ = [["r12", "r13", "r14", "r15"], ["r8", "r9", "r10", "r11"], ["rcx", "rsi", "rdx", "rdi"]]
INT_MIN = 1 << 255
NEGATE = {"Below": "AboveEqual", "AboveEqual": "Below", "Above": "BelowEqual", "BelowEqual": "Above",
          "Less": "GreaterEqual", "GreaterEqual": "Less", "Greater": "LessEqual", "LessEqual": "Greater",
          "Equal": "NotEqual", "NotEqual": "Equal"}
CC = {"Below": "b", "AboveEqual": "ae", "Above": "a", "BelowEqual": "be", "Less": "l", "GreaterEqual": "ge",
      "Greater": "g", "LessEqual": "le", "Equal": "e", "NotEqual": "ne"}


class Lit:
    """a literal known to the emitter: four limbs with a class each (Z zero, B non-zero and equal to its
    sign-extended low 32 bits, U anything else); the emitter's decisions only read the class."""

    def __init__(self, name, cls, int_min=None, value=None):
        self.cls = cls
        self.cons = []
        if value is not None:
            self.limbs = [BitVecVal((value >> (64 * i)) & M64, 64) for i in range(4)]
        else:
            self.limbs = []
            for i, c in enumerate(cls):
                v = BitVec("%s_l%d" % (name, i), 64)
                b = SignExt(32, Extract(31, 0, v)) == v
                if c == "Z":
                    v = BitVecVal(0, 64)
                elif c == "B":
                    self.cons += [b, v != 0]
                else:
                    self.cons.append(Not(b))
                self.limbs.append(v)
        self.value = cat(self.limbs)
        self.int_min = int_min
        if int_min is True:
            self.cons.append(self.value == BitVecVal(INT_MIN, 256))
        elif int_min is False:
            self.cons.append(self.value != BitVecVal(INT_MIN, 256))
        self.succ = None        # the literal value + 1, pre-classified (lt/slt rewrite a literal on the left)

    def is_zero(self):
        return all(c == "Z" for c in self.cls)

    def bounded(self, i=None):
        if i is None:
            return all(c in "ZB" for c in self.cls)
        return self.cls[i] in "ZB"


class Elem:
    n = 0

    def __init__(self, value, greg=None, soff=False, avx=None, lit=None, on_stack=False, moved_from="Unknown"):
        Elem.n += 1
        self.id = Elem.n
        self.value = value
        self.greg, self.avx, self.lit = greg, avx, lit
        self.soff = ("S%d" % self.id) if soff else None
        self.moved_from = moved_from
        self.on_stack = on_stack
        self.deferred = None


class Emitter:
    def __init__(self, m, free_g, spill_g=None, free_avx=(8, 9, 10, 11)):
        self.m = m
        self.free_g = list(free_g)
        self.spill_g = spill_g              # register index taken from an unrelated element when none is free
        self.free_avx = list(free_avx)
        self.cons = []
        self.dc = None                      # (elem, negated_elem, comparison)
        self.ro = 0

    # ------------------------------------------------------------ machine initialisation for an element
    def place(self, e):
        m = self.m
        if e.greg is not None:
            for r, v in zip(GPQ[e.greg], limbs(e.value)):
                m.reg[r] = v
        if e.soff:
            for i, v in enumerate(limbs(e.value)):
                m.mem[(e.soff, 8 * i)] = v
        if e.avx is not None:
            m.ymm[e.avx] = e.value
        if e.lit is not None:
            self.cons += e.lit.cons
            self.cons.append(e.value == e.lit.value)

    # ------------------------------------------------------------ allocation (virtual_stack.cpp:783, :848)
    def has_free_general_reg(self):
        return bool(self.free_g)

    def alloc_general_reg(self):
        e = Elem(None)
        self.insert_general_reg(e)
        return e

    def insert_general_reg(self, e):
        if e.greg is not None:
            return
        if self.free_g:
            e.greg = self.free_g.pop(0)
        else:
            assert self.spill_g is not None, "no general register to spill"
            g = self.spill_g
            self.spill_g = None
            # emitter.cpp:1149 mov_general_reg_to_mem: the victim's limbs go to its stack offset
            for i, r in enumerate(GPQ[g]):
                self.m.mov(Mem("SPILL%d" % g, 8 * i), r)
            e.greg = g

    def alloc_avx_reg(self):
        e = Elem(None)
        e.avx = self.free_avx.pop(0)
        return e

    def insert_avx_reg(self, e):
        if e.avx is None:
            e.avx = self.free_avx.pop(0)

    # ------------------------------------------------------------ moves
    def mov_literal_to_gpq256(self, lit, gpq):      # :1950 (no deferred comparison here: it was discharged)
        for i in range(4):
            if lit.cls[i] == "Z":
                self.m.xor_(R32(gpq[i]), R32(gpq[i]))
            else:
                self.m.mov(gpq[i], lit.limbs[i])

    def mov_stack_offset_to_gpq256(self, soff, gpq):   # :1978
        for i in range(4):
            self.m.mov(gpq[i], Mem(soff, 8 * i))

    def mov_literal_to_general_reg(self, e):        # :2262
        self.insert_general_reg(e)
        self.mov_literal_to_gpq256(e.lit, GPQ[e.greg])

    def mov_stack_offset_to_general_reg(self, e):   # :2270
        self.insert_general_reg(e)
        self.mov_stack_offset_to_gpq256(e.soff, GPQ[e.greg])

    def mov_avx_reg_to_stack_offset(self, e):       # :2195
        e.soff = "S%d" % e.id
        e.moved_from = "AvxReg"
        self.m.avx("vmovaps")
        for i, v in enumerate(limbs(self.m.yget(e.avx))):
            self.m.mem[(e.soff, 8 * i)] = v

    def mov_avx_reg_to_general_reg(self, e):        # :2255
        self.mov_avx_reg_to_stack_offset(e)
        self.mov_stack_offset_to_general_reg(e)

    def mov_general_reg_to_stack_offset(self, e):   # :2216
        e.soff = "S%d" % e.id
        e.moved_from = "GprReg"
        for i, r in enumerate(GPQ[e.greg]):
            self.m.mov(Mem(e.soff, 8 * i), r)

    def mov_stack_elem_to_general_reg(self, e):     # :2090
        if e.greg is not None:
            return
        if e.lit is not None:
            self.mov_literal_to_general_reg(e)
        elif e.soff:
            self.mov_stack_offset_to_general_reg(e)
        else:
            self.mov_avx_reg_to_general_reg(e)

    def mov_literal_to_ymm(self, lit, y):           # :2031 (every form loads the exact 256-bit value)
        self.m.avx("vmov/vpxor/vpcmpeqd literal")
        self.m.yset(y, lit.value)

    def mov_literal_to_avx_reg(self, e):            # :2173
        self.insert_avx_reg(e)
        self.mov_literal_to_ymm(e.lit, e.avx)

    def mov_stack_offset_to_avx_reg(self, e):       # :2180
        self.insert_avx_reg(e)
        self.m.avx("vmovaps")
        self.m.yset(e.avx, cat([self.m.val(Mem(e.soff, 8 * i)) for i in range(4)]))

    # ------------------------------------------------------------ :1161 release_general_reg (live set is empty)
    def release_general_reg(self, e):
        if e.on_stack and not e.soff and e.lit is None and e.avx is None:
            if self.has_free_general_reg():
                n = self.alloc_general_reg()
                for a, b in zip(GPQ[n.greg], GPQ[e.greg]):
                    self.m.mov(a, b)
                n.greg, e.greg = e.greg, n.greg          # Stack::swap_general_regs
                n.value = e.value
                return n
            self.mov_general_reg_to_stack_offset(e)
        n = Elem(e.value, greg=e.greg)                    # Stack::release_general_reg
        e.greg = None
        return n

    # ------------------------------------------------------------ :1781
    def order_index(self, e):
        if e.greg is not None:
            live = e.on_stack
            if e.lit is not None:
                if not live:
                    return 2
                return 3 if (e.avx is not None or e.soff) else 5
            if not live:
                return 0
            return 1 if (e.avx is not None or e.soff) else 4
        if e.lit is not None:
            return 9 if e.lit.bounded() else 6
        if e.soff:
            return 7
        return 8

    # ------------------------------------------------------------ :5643
    def prepare_general_dest_and_source(self, commutative, dst, src):
        if dst is src:
            if dst.greg is None:
                self.mov_stack_elem_to_general_reg(dst)
            return dst, "G", src, "G"
        if commutative:
            if self.order_index(src) < self.order_index(dst):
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

    # ------------------------------------------------------------ :5723
    def get_general_dest_and_source(self, commutative, dst_in, src_in):
        dst, dl, src, sl = self.prepare_general_dest_and_source(commutative, dst_in, src_in)
        new_dst = self.release_general_reg(dst)
        if dst is src:
            return new_dst, dl, new_dst, sl
        return new_dst, dl, src, sl

    # ------------------------------------------------------------ :5742
    def get_operand(self, e, loc, always_add_literal=False):
        if loc == "S":
            return ("mem", e.soff)
        if loc == "G":
            return ("gpq", GPQ[e.greg])
        if loc == "L":
            if not always_add_literal and e.lit.bounded():
                # literal_to_imm256 :100: static_cast<int32_t>(limb), sign-extended by the instruction
                return ("imm", [SignExt(32, Extract(31, 0, l)) for l in e.lit.limbs])
            return ("mem", self.rodata(e.lit))
        return ("ymm", e.avx)

    def rodata(self, lit):
        self.ro += 1
        name = "RO%d" % self.ro
        for i in range(4):
            self.m.mem[(name, 8 * i)] = lit.limbs[i]
        return name

    # ------------------------------------------------------------ :5771
    def general_bin_instr(self, i0, i1, dst, dl, src, sl, is_no_operation):
        m = self.m
        ins = [getattr(m, i0)] + [getattr(m, i1)] * 3
        dk, dop = self.get_operand(dst, dl)
        sk, sop = self.get_operand(src, sl)
        assert sk != "ymm"
        ix = [0]

        def emit(d, s, limb):
            if NEG == "droplimb" and limb == 2 and ix[0] > 0:
                ix[0] += 1
                return
            ins[ix[0]](d, s)
            ix[0] += 1

        def nop(i, limb_i):
            if src.lit is None:
                return False
            if NEG == "skipcarry" and src.lit.cls[limb_i] == "Z":
                return True
            return is_no_operation(i, src.lit.cls[limb_i])

        assert dk == "gpq"                  # every comparison caller has the destination in a general register
        if sk == "gpq":
            for i in range(4):
                if not nop(ix[0], i):
                    emit(dop[i], sop[i], i)
        elif sk == "mem":
            if src.lit is None:
                for i in range(4):
                    emit(dop[i], Mem(sop, 8 * i), i)
            else:
                for i in range(4):
                    if not nop(ix[0], i):
                        if src.lit.bounded(i) or NEG == "imm32":
                            # (as_.*GI)(dst, x): x fits a sign-extended imm32
                            emit(dop[i], SignExt(32, Extract(31, 0, src.lit.limbs[i])), i)
                        else:
                            emit(dop[i], Mem(sop, 8 * i), i)
        else:
            for i in range(4):
                if not nop(ix[0], i):
                    emit(dop[i], sop[i], i)
        return ix[0]

    # ------------------------------------------------------------ :1694 / :1728 discharge
    def discharge_deferred_comparison(self):
        if self.dc is None:
            return
        e, ne, comp = self.dc
        self.dc = None
        if e is not None:
            self.discharge_elem(e, comp)
        if ne is not None:
            self.discharge_elem(ne, NEGATE[comp])

    def discharge_elem(self, e, comp):
        self.insert_avx_reg(e)
        self.m.setcc(CC[comp])
        self.m.movzx8(R32("rax"), "rax")
        self.m.avx("vmovd")
        self.m.yset(e.avx, ZeroExt(224, Extract(31, 0, self.m.get("rax"))))
        e.deferred = None
        e.value = self.m.yget(e.avx)

    def push_deferred_comparison(self, comp):
        e = Elem(None, on_stack=True)
        e.deferred = True
        self.dc = (e, None, comp)
        self.m.flags_live = True
        return e

    # ------------------------------------------------------------ :2415-2444
    def LT(self, a, b):
        return self.lt(a, b)

    def GT(self, a, b):
        if NEG == "swapped":
            return self.lt(a, b)
        return self.lt(b, a)

    def SLT(self, a, b):
        return self.slt(a, b)

    def SGT(self, a, b):
        return self.slt(b, a)

    # ------------------------------------------------------------ :4008
    def lt(self, pre_dst, pre_src):
        if pre_dst is pre_src:
            return ("lit", 0)
        if pre_dst.lit is not None and pre_src.lit is not None:
            return ("fold",)
        self.discharge_deferred_comparison()
        negate = False
        if pre_dst.lit is not None:
            succ = pre_dst.lit.succ
            pre_dst = Elem(succ.value, lit=succ)
            self.cons += succ.cons
            pre_dst, pre_src = pre_src, pre_dst
            negate = True
        if pre_src.lit is not None and pre_src.lit.is_zero():
            return ("lit", 0)
        dst, dl, src, sl = self.get_general_dest_and_source(False, pre_dst, pre_src)
        self.general_bin_instr("cmp", "sbb", dst, dl, src, sl, lambda i, c: i == 0 and c == "Z")
        if NEG == "signed":
            return ("cmp", self.push_deferred_comparison("GreaterEqual" if negate else "Less"))
        if NEG == "zfabove":
            return ("cmp", self.push_deferred_comparison("Above" if negate else "BelowEqual"))
        return ("cmp", self.push_deferred_comparison("AboveEqual" if negate else "Below"))

    # ------------------------------------------------------------ :4054
    def slt(self, pre_dst, pre_src):
        if pre_dst is pre_src:
            return ("lit", 0)
        if pre_dst.lit is not None and pre_src.lit is not None:
            return ("fold",)
        negate = False
        if pre_dst.lit is not None:
            succ = pre_dst.lit.succ
            pre_dst = Elem(succ.value, lit=succ)
            self.cons += succ.cons
            pre_dst, pre_src = pre_src, pre_dst
            negate = True
        if pre_src.lit is not None and pre_src.lit.int_min:
            return ("lit", 0)
        if pre_src.lit is not None and pre_src.lit.is_zero():
            r = self.issigned(pre_dst)
            if r is not None:
                return ("cmp", self.push_deferred_comparison(NEGATE[r] if negate else r))
            return ("lit", 1 if negate else 0)
        self.discharge_deferred_comparison()
        dst, dl, src, sl = self.get_general_dest_and_source(False, pre_dst, pre_src)
        self.general_bin_instr("cmp", "sbb", dst, dl, src, sl, lambda i, c: i == 0 and c == "Z")
        if NEG == "unsigned":
            return ("cmp", self.push_deferred_comparison("AboveEqual" if negate else "Below"))
        return ("cmp", self.push_deferred_comparison("GreaterEqual" if negate else "Less"))

    # ------------------------------------------------------------ :3030
    def issigned(self, e):
        if self.dc is not None and (e is self.dc[0] or e is self.dc[1]):
            return None
        self.discharge_deferred_comparison()
        m = self.m
        if e.greg is not None:
            g = GPQ[e.greg]
            m.test(g[3], g[3])
            return "Less"
        if e.avx is not None:
            m.avx("vmovmskpd")
            y = m.yget(e.avx)
            m.setr("rax", ZeroExt(60, Concat(Extract(255, 255, y), Extract(191, 191, y), Extract(127, 127, y), Extract(63, 63, y))))
            m.test(R32("rax"), 8)
            return "NotEqual"
        m.mov("rax", Mem(e.soff, 24))
        m.test("rax", "rax")
        return "Less"

    # ------------------------------------------------------------ :5917
    def prepare_avx_or_general_arguments_commutative(self, dst, src):
        if dst is src:
            if dst.avx is not None:
                return dst, "A", src, "A"
            if dst.greg is not None:
                return dst, "G", src, "G"
            if dst.lit is not None:
                self.mov_literal_to_avx_reg(dst)
                return dst, "A", src, "A"
            if dst.moved_from == "GprReg":
                self.mov_stack_offset_to_general_reg(dst)
                return dst, "G", src, "G"
            self.mov_stack_offset_to_avx_reg(dst)
            return dst, "A", src, "A"
        if dst.avx is not None and src.avx is not None:
            return dst, "A", src, "A"
        if dst.avx is not None and src.lit is not None:
            return dst, "A", src, "L"
        if dst.lit is not None and src.avx is not None:
            return src, "A", dst, "L"
        if dst.avx is not None and src.soff:
            return dst, "A", src, "S"
        if dst.soff and src.avx is not None:
            return src, "A", dst, "S"
        if dst.lit is not None and src.soff:
            self.mov_literal_to_avx_reg(dst)
            return dst, "A", src, "S"
        if dst.soff and src.lit is not None:
            self.mov_literal_to_avx_reg(src)
            return src, "A", dst, "S"
        if dst.soff and src.soff:
            if dst.moved_from == "GprReg" or src.moved_from == "GprReg":
                self.mov_stack_offset_to_general_reg(dst)
                return dst, "G", src, "S"
            self.mov_stack_offset_to_avx_reg(dst)
            return dst, "A", src, "S"
        assert dst.greg is not None or src.greg is not None
        return self.prepare_general_dest_and_source(True, dst, src)

    # ------------------------------------------------------------ :6061 (live set empty)
    def get_avx_or_general_arguments_commutative(self, dst_in, src_in):
        dst, dl, src, sl = self.prepare_avx_or_general_arguments_commutative(dst_in, src_in)
        if dl == "G":
            n = self.release_general_reg(dst)
            if dst is src:
                return n, n, dl, n, sl
            return n, n, dl, src, sl
        if dst.on_stack:
            if not src.on_stack and sl == "A":
                n = Elem(src.value, avx=src.avx)        # Stack::release_avx_reg(src)
                src.avx = None
                return n, dst, dl, n, sl
            n = self.alloc_avx_reg()
            return n, dst, dl, src, sl
        n = Elem(dst.value, avx=dst.avx)                 # Stack::release_avx_reg(dst)
        dst.avx = None
        if dst is src:
            return n, n, dl, n, sl
        return n, n, dl, src, sl

    # ------------------------------------------------------------ :6111 (xor / vpxor instance)
    def avx_or_general_xor(self, dst, left, ll, right, rl):
        m = self.m
        if ll == "G":
            self.general_bin_instr("xor_", "xor_", left, ll, right, rl, lambda i, c: c == "Z")
            return
        lk, lop = self.get_operand(left, ll)
        rk, rop = self.get_operand(right, rl, True)
        assert lk == "ymm"
        m.avx("vpxor")
        if rk == "ymm":
            m.yset(dst.avx, m.yget(lop) ^ m.yget(rop))
        else:
            assert rk == "mem"
            m.yset(dst.avx, m.yget(lop) ^ cat([m.val(Mem(rop, 8 * i)) for i in range(4)]))

    # ------------------------------------------------------------ :2912
    def EQ(self, pre_dst, pre_src):
        m = self.m
        if pre_dst is pre_src:
            return ("lit", 1)
        if pre_dst.lit is not None and pre_src.lit is not None:
            return ("fold",)
        if pre_dst.lit is not None and pre_dst.lit.is_zero():
            return self.push_iszero(pre_src)
        if pre_src.lit is not None and pre_src.lit.is_zero():
            return self.push_iszero(pre_dst)
        self.discharge_deferred_comparison()
        dst, left, ll, right, rl = self.get_avx_or_general_arguments_commutative(pre_dst, pre_src)
        self.avx_or_general_xor(dst, left, ll, right, rl)
        if ll == "A":
            y = m.yget(dst.avx)
            m.vptest(y, y)
        else:
            g = GPQ[dst.greg]
            m.or_(g[0], g[1])
            if NEG == "eqlimb":
                m.or_(g[0], g[2])
            else:
                m.or_(g[2], g[3])
                m.or_(g[0], g[2])
        return ("cmp", self.push_deferred_comparison("Equal"))

    # ------------------------------------------------------------ :5872 get_una_arguments(false, ...)
    def get_una_arguments_ro(self, e):
        if e.avx is None:
            if e.greg is not None:
                return e, "G"
            if e.moved_from == "GprReg":
                self.mov_stack_offset_to_general_reg(e)
                return e, "G"
            self.mov_stack_offset_to_avx_reg(e)
        return e, "A"

    # ------------------------------------------------------------ :2974 / :3015
    def push_iszero(self, e):
        m = self.m
        if e.lit is not None:
            return ("fold",)
        if self.dc is not None and (e is self.dc[0] or e is self.dc[1]):
            # Stack::negate_if_deferred_comparison (virtual_stack.cpp:420)
            d0, d1, comp = self.dc
            if e is d0:
                if d1 is None:
                    d1 = Elem(None, on_stack=True)
                    d1.deferred = True
                    self.dc = (d0, d1, comp)
                return ("neg", d0 if NEG == "nonegate" else d1)
            if d0 is None:
                d0 = Elem(None, on_stack=True)
                d0.deferred = True
                self.dc = (d0, d1, comp)
            return ("neg", d1 if NEG == "nonegate" else d0)
        self.discharge_deferred_comparison()
        left, loc = self.get_una_arguments_ro(e)
        if loc == "A":
            y = m.yget(left.avx)
            m.vptest(y, y)
        else:
            g = GPQ[left.greg]
            if left.on_stack:
                m.mov("rax", g[0])
                for i in range(1, 4):
                    m.or_("rax", g[i])
            else:
                m.or_(g[0], g[1])
                m.or_(g[2], g[3])
                m.or_(g[0], g[2])
        return ("cmp", self.push_deferred_comparison("Equal"))

    # ------------------------------------------------------------ :3767 jumpi_comparison
    def jumpi_comparison(self, cond, dest_is_cond_copy=False, copies_on_stack=(False, False)):
        """returns the Comparison the conditional jump uses.  copies_on_stack: whether the plain / negated deferred
        element is still referenced by the stack (it is then materialised with setcc before the jump)."""
        m = self.m
        dc = self.dc
        self.dc = None
        mats = []
        if dc is not None:
            e, ne, comp = dc
            if e is not None and copies_on_stack[0]:
                self.discharge_elem(e, comp)
                mats.append((e, False))
            if ne is not None and copies_on_stack[1]:
                self.discharge_elem(ne, NEGATE[comp])
                mats.append((ne, True))
            if cond is e:
                return comp, mats
            if cond is ne:
                return NEGATE[comp], mats
        if cond.avx is not None:
            y = m.yget(cond.avx)
            m.vptest(y, y)
        elif cond.greg is not None:
            g = GPQ[cond.greg]
            if not cond.on_stack:
                m.or_(g[1], g[0])
                m.or_(g[2], g[3])
                m.or_(g[1], g[2])
            else:
                m.mov("rax", g[0])
                m.or_("rax", g[1])
                m.or_("rax", g[2])
                m.or_("rax", g[3])
        else:
            self.mov_stack_offset_to_avx_reg(cond)
            y = m.yget(cond.avx)
            m.vptest(y, y)
        return "NotEqual", mats


# =============================================================================================== proof driver
LOCSETS = [s for s in itertools.product([0, 1], repeat=3) if any(s)]          # (general, stack, avx)
CLASSES = list(itertools.product("ZBU", repeat=4))


def mk_elem(name, locs, greg, on_stack, lit=None, moved_from="Unknown"):
    v = BitVec(name, 256)
    return Elem(v, greg=greg if locs[0] else None, soff=bool(locs[1]), avx=(0 if name == "x" else 1) if locs[2] else None,
                lit=lit, on_stack=on_stack, moved_from=moved_from)


def s_lt(a, b):
    return a < b


def u_lt(a, b):
    return ULT(a, b)


stats = {"proved": 0, "sat": 0, "unknown": 0, "layouts": 0}
fails = []


def prove(label, cons, bad):
    s = SolverFor("QF_BV")
    s.set("timeout", 120000)
    s.add(*cons)
    s.add(Or(*bad))
    r = s.check()
    if r == unsat:
        stats["proved"] += 1
    elif r == sat:
        stats["sat"] += 1
        if len(fails) < 25:
            mdl = s.model()
            fails.append((label, {str(d): hex(mdl[d].as_long()) for d in mdl.decls() if "init_" not in str(d)}))
    else:
        stats["unknown"] += 1
        fails.append((label, "unknown"))


def finish(label, em, res, spec_bool, extra_ops=None):
    """res: emitter result.  Checks (1) fused jcc, (2) materialised setcc, (3) both after ISZERO negation,
    and that nothing between the compare and its consumers wrote flags."""
    m = em.m
    stats["layouts"] += 1
    if res[0] == "lit":
        prove(label + " literal", em.cons, [BoolVal(bool(res[1])) != spec_bool])
        return
    assert res[0] == "cmp"
    e = res[1]
    _, _, comp = em.dc
    if extra_ops:
        extra_ops(em)
    # ISZERO on the deferred element (no code): negated element
    r2 = em.push_iszero(e)
    assert r2[0] == "neg"
    ne = r2[1]
    # fused: JUMPI on e and on ne (two independent continuations of the same machine state)
    snap = em.dc
    c1, _ = em.jumpi_comparison(e)
    j1 = m.cond(CC[c1])
    em.dc = snap
    c2, _ = em.jumpi_comparison(ne)
    j2 = m.cond(CC[c2])
    bad = [j1 != spec_bool, j2 != Not(spec_bool)]
    # materialised: both elements discharged (setcc; movzx; vmovd)
    em.dc = snap
    em.discharge_deferred_comparison()
    one, zero = BitVecVal(1, 256), BitVecVal(0, 256)
    bad += [m.yget(e.avx) != If(spec_bool, one, zero), m.yget(ne.avx) != If(spec_bool, zero, one)]
    if m.clobbers:
        fails.append((label, "flags clobbered while deferred: %s" % m.clobbers))
        stats["sat"] += 1
    prove(label, em.cons, bad)


def machine():
    m = X86()
    for g in GPQ:
        for r in g:
            m.get(r)
    m.get("rax")
    return m


def run_binary(opname, signed):
    spec = s_lt if signed else u_lt
    regs = [(0, 1), (2, 0), (1, 2)]                  # (dst-side register, src-side register)
    # ---- both operands dynamic
    for la, lb in itertools.product(LOCSETS, LOCSETS):
        for a_live, b_live in itertools.product([False, True], repeat=2):
            for free in ([], [0, 1, 2]):
                for ga, gb in (regs if not QUICK else regs[:1]):
                    m = machine()
                    used = set()
                    a = mk_elem("x", la, ga, a_live)
                    b = mk_elem("y", lb, gb, b_live)
                    if la[0]:
                        used.add(ga)
                    if lb[0]:
                        used.add(gb)
                    fr = [g for g in free if g not in used]
                    spill = None if fr else next(g for g in range(3) if g not in used)
                    em = Emitter(m, fr, spill)
                    em.place(a)
                    em.place(b)
                    res = getattr(em, opname)(a, b)
                    if opname in ("LT", "SLT"):
                        sp = spec(a.value, b.value)
                    else:
                        sp = spec(b.value, a.value)
                    finish("%s dyn/dyn a=%s b=%s live=%s%s free=%s regs=%s" % (opname, la, lb, a_live, b_live, bool(fr), (ga, gb)), em, res, sp)
    if NEG == "swapped":
        return              # the swapped wrapper is exercised on the dynamic layouts only
    # ---- one literal operand (either side).  A literal element may also sit in a register or a stack offset.
    lit_locs = [(0, 0), (1, 0), (0, 1)]              # extra locations of the literal element: none / general / stack
    for lit_side in ("a", "b"):
        for cls in (CLASSES if not QUICK else CLASSES[::7]):
            for int_min in ((False, True) if cls == ("Z", "Z", "Z", "U") else (None,)):
                for ll in lit_locs:
                    for lo in (LOCSETS if not QUICK else LOCSETS[::2]):
                        for o_live in (False, True):
                            for free in ([], [0, 1, 2]):
                                m = machine()
                                # which literal does the chain see?  EVM `a < b` (LT) / `a > b` (GT): emitter lt(x, y) with
                                # (x, y) = (a, b) for LT/SLT and (b, a) for GT/SGT.  A literal x is rewritten to x + 1.
                                x_is_lit = (lit_side == "a") == (opname in ("LT", "SLT"))
                                L = Lit("L", cls, int_min=int_min if signed else None)
                                if x_is_lit:
                                    # the classified literal is x + 1; the element holds x = L - 1
                                    c = Lit("C", None, value=0)
                                    c.limbs = limbs(L.value - 1)
                                    c.value = L.value - 1
                                    c.cls = None
                                    c.cons = []
                                    c.succ = L
                                    c.is_zero = lambda: False
                                    c.bounded = lambda i=None: False
                                    lit_elem_lit = c
                                    litv = c.value
                                else:
                                    lit_elem_lit = L
                                    litv = L.value
                                used = set()
                                le = Elem(BitVec("lv", 256), greg=1 if ll[0] else None, soff=bool(ll[1]), lit=lit_elem_lit)
                                if x_is_lit and (ll[0] or ll[1]):
                                    continue          # the rewritten literal x + 1 is a fresh literal-only element
                                oe = mk_elem("x", lo, 0, o_live)
                                if ll[0]:
                                    used.add(1)
                                if lo[0]:
                                    used.add(0)
                                fr = [g for g in free if g not in used]
                                spill = None if fr else next(g for g in range(3) if g not in used)
                                em = Emitter(m, fr, spill)
                                if x_is_lit:
                                    em.cons.append(le.value == litv)
                                    em.cons += L.cons
                                else:
                                    em.place(le)
                                em.place(oe)
                                a, b = (le, oe) if lit_side == "a" else (oe, le)
                                res = getattr(em, opname)(a, b)
                                if res[0] == "fold":
                                    continue
                                sp = spec(a.value, b.value) if opname in ("LT", "SLT") else spec(b.value, a.value)
                                finish("%s lit %s cls=%s intmin=%s litloc=%s other=%s live=%s free=%s" %
                                       (opname, lit_side, "".join(cls), int_min, ll, lo, o_live, bool(fr)), em, res, sp)


def run_eq():
    for la, lb in itertools.product(LOCSETS, LOCSETS):
        for a_live, b_live in itertools.product([False, True], repeat=2):
            for mf in (("Unknown", "Unknown"), ("GprReg", "Unknown"), ("Unknown", "GprReg")):
                for free in ([], [0, 1, 2]):
                    m = machine()
                    a = mk_elem("x", la, 0, a_live, moved_from=mf[0])
                    b = mk_elem("y", lb, 1, b_live, moved_from=mf[1])
                    used = {g for g, l in ((0, la), (1, lb)) if l[0]}
                    fr = [g for g in free if g not in used]
                    spill = None if fr else next(g for g in range(3) if g not in used)
                    em = Emitter(m, fr, spill)
                    em.place(a)
                    em.place(b)
                    res = em.EQ(a, b)
                    finish("EQ dyn/dyn a=%s b=%s live=%s%s mf=%s free=%s" % (la, lb, a_live, b_live, mf, bool(fr)), em, res, a.value == b.value)
    lit_locs = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    for lit_side in ("a", "b"):
        for cls in (CLASSES if not QUICK else CLASSES[::7]):
            for ll in lit_locs:
                for lo in (LOCSETS if not QUICK else LOCSETS[::2]):
                    for o_live, l_live in itertools.product([False, True], repeat=2):
                        for free in ([], [0, 1, 2]):
                            m = machine()
                            L = Lit("L", cls)
                            le = Elem(BitVec("lv", 256), greg=1 if ll[0] else None, soff=bool(ll[1]), avx=1 if ll[2] else None,
                                      lit=L, on_stack=l_live)
                            oe = mk_elem("x", lo, 0, o_live)
                            used = {g for g, f in ((1, ll[0]), (0, lo[0])) if f}
                            fr = [g for g in free if g not in used]
                            spill = None if fr else next(g for g in range(3) if g not in used)
                            em = Emitter(m, fr, spill)
                            em.place(le)
                            em.place(oe)
                            a, b = (le, oe) if lit_side == "a" else (oe, le)
                            res = em.EQ(a, b)
                            if res[0] == "fold":
                                continue
                            finish("EQ lit %s cls=%s litloc=%s other=%s live=%s%s free=%s" % (lit_side, "".join(cls), ll, lo, o_live, l_live, bool(fr)),
                                   em, res, a.value == b.value)


def run_iszero_and_jumpi():
    for la in LOCSETS:
        for live in (False, True):
            for mf in ("Unknown", "GprReg"):
                for g in range(3):
                    m = machine()
                    a = mk_elem("x", la, g, live, moved_from=mf)
                    fr = [r for r in range(3) if not (la[0] and r == g)]
                    em = Emitter(m, fr)
                    em.place(a)
                    res = em.push_iszero(a)
                    finish("ISZERO x=%s live=%s mf=%s reg=%d" % (la, live, mf, g), em, res, a.value == 0)
                    # generic JUMPI condition (not a deferred comparison): jump taken iff value != 0
                    m = machine()
                    a = mk_elem("x", la, g, live, moved_from=mf)
                    em = Emitter(m, fr)
                    em.place(a)
                    comp, _ = em.jumpi_comparison(a)
                    stats["layouts"] += 1
                    prove("JUMPI generic cond x=%s live=%s reg=%d" % (la, live, g), em.cons, [m.cond(CC[comp]) != (a.value != 0)])
                    # SLT(x, 0) / SGT(0, x): issigned
                    for opname in ("SLT", "SGT"):
                        m = machine()
                        a = mk_elem("x", la, g, live, moved_from=mf)
                        z = Elem(BitVecVal(0, 256), lit=Lit("Zr", ("Z", "Z", "Z", "Z")))
                        em = Emitter(m, fr)
                        em.place(a)
                        res = em.SLT(a, z) if opname == "SLT" else em.SGT(z, a)
                        finish("%s x<0 x=%s live=%s reg=%d" % (opname, la, live, g), em, res, a.value < 0)
                    # SGT(x, -1) / SLT(-1, x): literal -1 on the left is rewritten to 0 with negation: x >= 0
                    for opname in ("SLT", "SGT"):
                        m = machine()
                        a = mk_elem("x", la, g, live, moved_from=mf)
                        mone = Lit("M1", None, value=(1 << 256) - 1)
                        mone.cls = None
                        mone.succ = Lit("Zr", ("Z", "Z", "Z", "Z"))
                        mone.is_zero = lambda: False
                        z = Elem(BitVecVal(-1, 256), lit=mone)
                        em = Emitter(m, fr)
                        em.place(a)
                        res = em.SLT(z, a) if opname == "SLT" else em.SGT(a, z)
                        finish("%s x>-1 x=%s live=%s reg=%d" % (opname, la, live, g), em, res, a.value > -1)


def run_flag_survival():
    """instructions the emitter may emit between push_deferred_comparison and the jcc / setcc that consumes it
    (emitter.cpp: read_context_address :3907, read_evmc_tx_context_address :3928, read_context_uint32_to_word :3967,
    read_evmc_tx_context_uint64_to_word :3985, read_mem_be :2346, a general-register spill :1139, an AVX spill :1109,
    the other polarity's setcc :1728, non_literal_jump_dest_operand :3634, write_to_final_stack_offsets :1384,
    adjust_by_stack_delta<true> :1365)."""
    def between(variant):
        def f(em):
            m = em.m
            g = GPQ[2]
            deferred = variant != "xorzero"         # negative control: the has_deferred_comparison() test reads false
            # spill of a general register for alloc_general_reg
            for i in range(4):
                m.mov(Mem("SPILLX", 8 * i), GPQ[1][i])
            # read_context_address
            m.movbe(R32(g[2]), Mem("CTX", 0)); m.movbe(g[1], Mem("CTX", 4)); m.movbe(g[0], Mem("CTX", 12))
            if deferred:
                m.mov(g[3], 0)
            else:
                m.xor_(R32(g[3]), R32(g[3]))
            # read_evmc_tx_context_address
            m.mov(g[3], Mem("CTX", 64)); m.movbe(R32(g[2]), Mem("TX", 0)); m.movbe(g[1], Mem("TX", 4)); m.movbe(g[0], Mem("TX", 12))
            if deferred:
                m.mov(g[3], 0)
            else:
                m.xor_(R32(g[3]), R32(g[3]))
            # read_context_uint32_to_word / read_evmc_tx_context_uint64_to_word
            m.mov(R32(g[0]), Mem("CTX", 128))
            for i in (1, 2, 3):
                if deferred:
                    m.mov(R32(g[i]), 0)
                else:
                    m.xor_(R32(g[i]), R32(g[i]))
            m.mov(g[0], Mem("CTX", 64)); m.mov(g[0], Mem("TX", 32))
            # read_mem_be: movbe x4 or vpermq + vpshufb
            for i in range(4):
                m.movbe(g[3 - i], Mem("CTX", 160 + 8 * i))
            m.avx("vpermq"); m.avx("vpshufb")
            # AVX spill, write_to_final_stack_offsets, non_literal_jump_dest_operand, adjust_by_stack_delta<true>
            for nm in ("vmovaps", "vmovups", "vmovq", "vpinsrq", "vinserti128", "vpxor", "vpcmpeqd", "vmovd"):
                m.avx(nm)
            for i in range(4):
                m.mov(Mem("FINAL", 8 * i), GPQ[0][i])
                m.mov(GPQ[0][i], Mem("DEST", 8 * i))
            m.mov("rax", Mem("RSP", 48)); m.lea("rax", m.val("rax") + 3); m.lea("rbp", m.val("rbp") + 96); m.mov(Mem("RSP", 48), "rax")
        return f
    for variant in ("emitted", "xorzero") if NEG in (None, "xorzero") else ("emitted",):
        if (variant == "xorzero") != (NEG == "xorzero"):
            continue
        for opname, signed in (("LT", False), ("SLT", True)):
            m = machine()
            a = mk_elem("x", (1, 0, 0), 0, False)
            b = mk_elem("y", (1, 0, 0), 1, False)
            em = Emitter(m, [2])
            em.place(a); em.place(b)
            res = getattr(em, opname)(a, b)
            sp = (a.value < b.value) if signed else ULT(a.value, b.value)
            finish("flag survival %s (%s)" % (opname, variant), em, res, sp, extra_ops=between(variant))
        m = machine()
        a = mk_elem("x", (1, 0, 0), 0, False)
        b = mk_elem("y", (0, 1, 0), 1, False)
        em = Emitter(m, [1, 2])
        em.place(a); em.place(b)
        res = em.EQ(a, b)
        finish("flag survival EQ (%s)" % variant, em, res, a.value == b.value, extra_ops=between(variant))


def main():
    t0 = time.time()
    out = {"negctl": NEG, "quick": QUICK, "sections": {}}

    def section(name, fn):
        before = dict(stats)
        fn()
        d = {k: stats[k] - before[k] for k in stats}
        d["seconds"] = round(time.time() - t0, 1)
        out["sections"][name] = d
        print("%-28s %s" % (name, d), flush=True)

    only = None
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1].split(",")
    plan = [("LT", lambda: run_binary("LT", False)), ("GT", lambda: run_binary("GT", False)),
            ("SLT", lambda: run_binary("SLT", True)), ("SGT", lambda: run_binary("SGT", True)),
            ("EQ", run_eq), ("ISZERO/JUMPI/issigned", run_iszero_and_jumpi), ("flag-survival", run_flag_survival)]
    for name, fn in plan:
        if only and name.split("/")[0] not in only:
            continue
        section(name, fn)
    out["total"] = dict(stats)
    out["failures"] = [list(map(str, f)) for f in fails]
    out["seconds"] = round(time.time() - t0, 1)
    here = os.path.dirname(os.path.abspath(__file__))
    tag = ("_negctl_" + NEG) if NEG else ""
    if only:
        tag += "_" + "-".join(only)
    json.dump(out, open(os.path.join(here, "..", "results", "z3_cmp%s%s.json" % (tag, "_quick" if QUICK else "")), "w"), indent=1)
    print("TOTAL", stats, "seconds", out["seconds"])
    for f in fails[:5]:
        print("  FAIL", str(f)[:600])


if __name__ == "__main__":
    main()
