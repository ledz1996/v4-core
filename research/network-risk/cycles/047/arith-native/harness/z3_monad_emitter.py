"""z3 model of the instruction sequences the Monad x86 compiler emits for the sensitive opcodes of this
checkout's PoolManager bytecode (paths and operands from results/monad_emitter_sites.PoolManager.json):

  MUL by a literal with a zero qword      emitter.cpp:7163 mul_optimized -> :6900 mul_with_bit_size(256, ...)
  MULMOD by 2^96 and 2^128                emitter.cpp:8171 mul_mod2 -> mul_with_bit_size(96|128, left, reg|mem)
  SHL/SHR/SAR by a literal                emitter.cpp:4944 shift_general_reg_or_stack_offset_by_literal
  SIGNEXTEND by literal index 1, 2, 15    emitter.cpp:4555 signextend_general_reg_or_stack_offset_by_int8

The emitter functions are ported statement by statement (same names) onto a tiny symbolic x86 machine whose
registers hold z3 64-bit vectors; the port is then run for every register-allocation scenario the three general
256-bit registers allow, and z3 proves result == specification for all operand values, plus that live operands,
rdx and rbx (reg_context) are preserved and pushes are balanced.

64x64 products are uninterpreted functions MULLO/MULHI (commutative by argument ordering) on both sides, so the
proof is about the carry network and operand selection; products with a literal power of two are exact shifts.
The specification side is the schoolbook sum of the same partial products, truncated to the bit size.
32-bit imul is modelled as the low half of MULLO of the full registers (low 32 bits of a product depend only on
the low 32 bits of the factors).

usage: python3 -I z3_monad_emitter.py [--negctl]
"""
import sys, os, json, itertools, time
from z3 import *

NEG = "--negctl" in sys.argv
M64 = (1 << 64) - 1
GPQ = [["r12", "r13", "r14", "r15"], ["r8", "r9", "r10", "r11"], ["rcx", "rsi", "rdx", "rdi"]]
RDX_REG, RDX_IX = 2, 2          # volatile_general_reg{2}; gpq256_regs_[2][2] == rdx

_mullo = Function("MULLO", BitVecSort(64), BitVecSort(64), BitVecSort(64))
_mulhi = Function("MULHI", BitVecSort(64), BitVecSort(64), BitVecSort(64))


def _const(t):
    t = simplify(t)
    return t.as_long() if is_bv_value(t) else None


def _ord(x, y):
    return (x, y) if x.get_id() <= y.get_id() else (y, x)


def mul_lo(x, y):
    for p, q in ((x, y), (y, x)):
        c = _const(q)
        if c is not None:
            if c == 0:
                return BitVecVal(0, 64)
            if c & (c - 1) == 0:
                return simplify(p << (c.bit_length() - 1))
    x, y = _ord(simplify(x), simplify(y))
    return _mullo(x, y)


def mul_hi(x, y):
    for p, q in ((x, y), (y, x)):
        c = _const(q)
        if c is not None:
            if c == 0:
                return BitVecVal(0, 64)
            if c & (c - 1) == 0:
                k = c.bit_length() - 1
                return BitVecVal(0, 64) if k == 0 else simplify(LShR(p, 64 - k))
    x, y = _ord(simplify(x), simplify(y))
    return _mulhi(x, y)


class Mem:
    def __init__(self, base, off=0, size=8):
        self.base, self.off, self.size = base, off, size

    def add(self, d):
        return Mem(self.base, self.off + d, self.size)


class R32:
    def __init__(self, r):
        self.r = r


class X86:
    """registers: 64-bit z3 terms; 'shadow' keeps, for a register written by a 32-bit move, the 64-bit term whose
    low half it holds (only used to name the factors of a 32-bit imul)."""

    def __init__(self):
        self.reg = {}
        self.shadow = {}
        self.mem = {}
        self.cf = None
        self.stack = []
        self.trace = []

    def get(self, r):
        if r not in self.reg:
            self.reg[r] = BitVec("init_" + r, 64)
        return self.reg[r]

    def val(self, op):
        if isinstance(op, str):
            return self.get(op)
        if isinstance(op, R32):
            return ZeroExt(32, Extract(31, 0, self.get(op.r)))
        if isinstance(op, Mem):
            k = (op.base, op.off)
            if k not in self.mem:
                self.mem[k] = BitVec("mem_%s_%d" % k, 64)
            return self.mem[k]
        if isinstance(op, int):
            return BitVecVal(op & M64, 64)
        return op

    def sh(self, op):
        if isinstance(op, R32):
            return self.shadow.get(op.r, self.get(op.r))
        if isinstance(op, str):
            return self.shadow.get(op, self.get(op))
        return self.val(op)

    def set(self, r, v, shadow=None):
        self.reg[r] = simplify(v)
        if shadow is None:
            self.shadow.pop(r, None)
        else:
            self.shadow[r] = shadow

    # ---- instructions
    def mov(self, dst, src):
        self.trace.append(("mov", dst, src))
        if isinstance(dst, R32):
            self.set(dst.r, ZeroExt(32, Extract(31, 0, self.val(src))), self.sh(src))
        else:
            self.set(dst, self.val(src), self.shadow.get(src) if isinstance(src, str) else None)

    def xor_zero(self, r):
        self.set(r, BitVecVal(0, 64))
        self.cf = BitVecVal(0, 1)

    def push(self, r):
        self.stack.append(self.get(r))

    def pop(self, r):
        self.set(r, self.stack.pop())

    def mulx(self, hi, lo, src):
        a, b = self.get("rdx"), self.val(src)
        l, h = mul_lo(a, b), mul_hi(a, b)
        self.set(lo, l)
        self.set(hi, h)             # identical destinations: the high half is kept (Intel SDM)

    def imul2(self, dst, src):
        if isinstance(dst, R32):
            v = mul_lo(self.sh(dst), self.sh(src))
            self.set(dst.r, ZeroExt(32, Extract(31, 0, v)), v)
        else:
            self.set(dst, mul_lo(self.get(dst), self.val(src)))
        self.cf = None

    def imul3(self, dst, src, imm):
        if isinstance(dst, R32):
            v = mul_lo(self.sh(src), BitVecVal(imm & M64, 64))
            self.set(dst.r, ZeroExt(32, Extract(31, 0, v)), v)
        else:
            self.set(dst, mul_lo(self.val(src), BitVecVal(imm & M64, 64)))   # imm32 sign-extended; callers pass bounded values
        self.cf = None

    def shl(self, dst, k):
        if isinstance(dst, R32):
            v = self.sh(dst) << k
            self.set(dst.r, ZeroExt(32, Extract(31, 0, v)), v)
        else:
            self.set(dst, self.get(dst) << k)
        self.cf = None

    def shr(self, dst, k):
        self.set(dst, LShR(self.get(dst), k))
        self.cf = None

    def sar(self, dst, k):
        self.set(dst, self.get(dst) >> k)
        self.cf = None

    def shld(self, dst, src, k):
        self.set(dst, (self.get(dst) << k) | LShR(self.get(src), 64 - k))
        self.cf = None

    def shrd(self, dst, src, k):
        self.set(dst, LShR(self.get(dst), k) | (self.val(src) << (64 - k)))
        self.cf = None

    def movsx16(self, dst, src):
        self.set(dst, SignExt(48, Extract(15, 0, self.val(src))))

    def _addc(self, dst, src, cin):
        if isinstance(dst, R32):
            a, b = Extract(31, 0, self.sh(dst)), Extract(31, 0, self.sh(src) if not isinstance(src, int) else self.val(src))
            s = ZeroExt(1, a) + ZeroExt(1, b) + ZeroExt(32, cin)
            full = self.sh(dst) + (self.sh(src) if not isinstance(src, int) else self.val(src)) + ZeroExt(63, cin)
            self.set(dst.r, ZeroExt(32, Extract(31, 0, s)), full)
            self.cf = Extract(32, 32, s)
        else:
            a, b = self.get(dst), self.val(src)
            s = ZeroExt(1, a) + ZeroExt(1, b) + ZeroExt(64, cin)
            self.set(dst, Extract(63, 0, s))
            self.cf = Extract(64, 64, s)

    def add(self, dst, src):
        self._addc(dst, src, BitVecVal(0, 1))

    def adc(self, dst, src, drop_carry=False):
        assert self.cf is not None, "adc reads flags clobbered by imul/shift"
        self._addc(dst, src, BitVecVal(0, 1) if drop_carry else self.cf)

    def and_(self, dst, src):
        if isinstance(dst, R32):
            self.set(dst.r, ZeroExt(32, Extract(31, 0, self.get(dst.r) & self.val(src))))
        else:
            self.set(dst, self.get(dst) & self.val(src))
        self.cf = BitVecVal(0, 1)


def div64_ceil(x):
    return (x + 63) // 64


def is_uint64_bounded(x):
    return x <= 0x7FFFFFFF          # emitter.cpp:246: value usable as a sign-extended imm32 without changing it


# ------------------------------------------------------------------ emitter.cpp:6452 .. 6659
def gpr_mul_by_gpq(m, is32, dst, left, right):
    m.mov(dst, right)
    if is32:
        m.imul2(R32(dst), R32(left) if isinstance(left, str) else left)
    else:
        m.imul2(dst, left)


def gpr_mul_by_uint64(m, is32, dst, left, pre_right):
    right = pre_right & 0xFFFFFFFF if is32 else pre_right
    if right == 0:
        m.xor_zero(dst)
    elif right & (right - 1) == 0:
        # gpr_mul_by_uint64_via_shl
        if is32:
            if isinstance(left, str):
                if dst != left or right == 1:
                    m.mov(R32(dst), R32(left))
            else:
                m.mov(R32(dst), left)
            if right > 1:
                m.shl(R32(dst), right.bit_length() - 1)
        else:
            if isinstance(left, str):
                if dst != left:
                    m.mov(dst, left)
            else:
                m.mov(dst, left)
            if right > 1:
                m.shl(dst, right.bit_length() - 1)
    else:
        assert is32 or is_uint64_bounded(right)
        if is32:
            m.imul3(R32(dst), left, right)
        else:
            m.imul3(dst, left, right)


def gpr_mul_by_rax_or_uint64(m, is32, dst, left, i):
    if is32:
        if i is not None:
            return gpr_mul_by_uint64(m, True, dst, left, i)
    elif i is not None and (is_uint64_bounded(i) or i & (i - 1) == 0):
        return gpr_mul_by_uint64(m, False, dst, left, i)
    gpr_mul_by_gpq(m, is32, dst, left, "rax")


ROW_ABSTRACT = False     # composition proofs replace the row routine by uninterpreted row limbs (see row_value)
_row_fn = {}
_havoc_n = [0]


def row_limbs(lvals, rax, bit_size):
    """uninterpreted limbs of (l * rax) mod 2^bit_size; the row lemma proves the emitted row code equals the
    schoolbook value of the same expression, so the two proof families compose."""
    n = div64_ceil(bit_size)
    out = []
    for k in range(n):
        f = _row_fn.setdefault((bit_size, k), Function("ROW_%d_%d" % (bit_size, k), *([BitVecSort(64)] * 7)))
        v = f(lvals[0], lvals[1], lvals[2], lvals[3], rax, BitVecVal(bit_size, 64))
        if k == n - 1 and bit_size & 63:
            v = ZeroExt(64 - (bit_size & 63), Extract((bit_size & 63) - 1, 0, v))
        out.append(v)
    return out


def mul_with_bit_size_by_rax(m, bit_size, dst, left, value_of_rax):
    has32 = bool(bit_size & 63) and (bit_size & 63) <= 32
    last_ix = div64_ceil(bit_size) - 1
    if ROW_ABSTRACT:
        lv = [m.get(r) for r in left] if isinstance(left, list) else [m.val(left.add(8 * i)) for i in range(4)]
        limbs = row_limbs(lv, m.get("rax"), bit_size)
        if has32:        # the row code leaves the last limb as a zero-extended 32-bit value (proved by the row lemma)
            limbs[-1] = ZeroExt(32, Extract(31, 0, limbs[-1]))
        for k, v in enumerate(limbs):
            m.set(dst[k], v)
        for r in ("rax", "rdx"):      # clobbered scratch registers: unknown afterwards
            _havoc_n[0] += 1
            m.set(r, BitVec("havoc_%d" % _havoc_n[0], 64))
        m.cf = None
        return

    def next_dst_pair(i):
        return ("rax" if i == last_ix - 1 else dst[i + 1]), (dst[0] if i == 0 else "rdx")

    def post_add(i):
        if last_ix == 1:
            if has32:
                m.add(R32(dst[1]), R32("rax"))
            else:
                m.add(dst[1], "rax")
        elif i > 0:
            if i == 1:
                m.add(dst[1], "rdx")
            else:
                m.adc(dst[i], "rdx", drop_carry=NEG)
            if i == last_ix - 1:
                if has32:
                    m.adc(R32(dst[last_ix]), R32("rax"))
                else:
                    m.adc(dst[last_ix], "rax")

    lop = (lambda i: left[i]) if isinstance(left, list) else (lambda i: left.add(8 * i))
    gpr_mul_by_rax_or_uint64(m, has32, dst[last_ix], lop(last_ix), value_of_rax)
    for i in range(last_ix):
        d1, d2 = next_dst_pair(i)
        m.mov("rdx", lop(i))
        m.mulx(d1, d2, "rax")
        post_add(i)


class MulEmitter:
    def __init__(self, bit_size, m, left, right, dst, tmp):
        self.bit_size, self.m, self.left, self.right, self.dst, self.tmp = bit_size, m, left, right, dst, tmp
        self.init = False
        self.has32 = bool(bit_size & 63) and (bit_size & 63) <= 32

    def rword(self, k):
        r = self.right
        if isinstance(r, int):
            return (r >> (64 * k)) & M64
        return r[k] if isinstance(r, list) else r.add(8 * k)

    def compose(self, sub_size):
        m, has32 = self.m, self.has32
        wc, N = div64_ceil(self.bit_size), div64_ceil(sub_size)
        i = wc - N
        lit = isinstance(self.right, int)
        if (not lit) or self.rword(i) != 0:
            # init_mul_dst
            mul_dst = self.tmp[:N] if self.init else self.dst[wc - N:wc]
            assert len(mul_dst) == N and all(x is not None for x in mul_dst), "not enough temporaries"
            lop = (lambda k: self.left[k]) if isinstance(self.left, list) else (lambda k: self.left.add(8 * k))
            # mul_sequence
            if lit and self.rword(wc - N) == 1:
                for k in range(N - 1):
                    m.mov(mul_dst[k], lop(k))
                k = N - 1
                if has32:
                    m.mov(R32(mul_dst[k]), R32(lop(k)) if isinstance(lop(k), str) else lop(k))
                else:
                    m.mov(mul_dst[k], lop(k))
            elif N > 1:
                if lit:
                    known = self.rword(wc - N)
                    m.mov("rax", known)
                else:
                    known = None
                    m.mov("rax", self.rword(wc - N))
                mul_with_bit_size_by_rax(m, sub_size, mul_dst, self.left, known)
            else:
                l0 = lop(0)
                if lit:
                    x = self.rword(wc - N)
                    if has32:
                        gpr_mul_by_uint64(m, True, mul_dst[0], l0, x)
                    elif is_uint64_bounded(x) or x & (x - 1) == 0:
                        gpr_mul_by_uint64(m, False, mul_dst[0], l0, x)
                    else:
                        m.mov(mul_dst[0], x)
                        m.imul2(mul_dst[0], l0)
                else:
                    r = self.rword(wc - N)
                    if has32:
                        m.mov(R32(mul_dst[0]), R32(r) if isinstance(r, str) else r)
                        m.imul2(R32(mul_dst[0]), R32(l0) if isinstance(l0, str) else l0)
                    else:
                        m.mov(mul_dst[0], r)
                        m.imul2(mul_dst[0], l0)
            # update_dst
            if self.init:
                ii, j = wc - N, 0
                first = True
                while ii < wc:
                    last32 = has32 and ii == wc - 1
                    d = R32(self.dst[ii]) if last32 else self.dst[ii]
                    s = R32(mul_dst[j]) if last32 else mul_dst[j]
                    if first:
                        m.add(d, s)
                        first = False
                    else:
                        m.adc(d, s)
                    ii += 1
                    j += 1
            else:
                self.init = True
        elif not self.init:
            m.xor_zero(self.dst[i])

    def emit(self):
        sub = self.bit_size
        while sub > 64:
            self.compose(sub)
            sub -= 64
        self.compose(sub)


def mul_with_bit_size(m, bit_size, left, right, sc):
    """sc: scenario dict {dst, tmp, spill, volatile_live} with general-register indices (None when absent).
    left: ('gpq', idx) | ('mem',) ; right: int literal | ('gpq', idx) | ('mem',).  Returns the dst gpq names."""
    table = [list(g) for g in GPQ]          # mutable copy of gpq256_regs_
    wc = div64_ceil(bit_size)
    lit = isinstance(right, int)
    required, needs_mulx = 0, True
    for i in range(wc):
        if (not lit) or ((right >> (64 * i)) & M64) != 0:
            if required == 0:
                required = wc
                needs_mulx = i != wc - 1
            else:
                required += wc - i
                break
    if required == 0:
        return None
    if required > wc:
        assert left[0] == "gpq", "scenario: left must be in a general register"
    dst, tmp = sc["dst"], sc["dst"]
    if required > 4:
        tmp = sc["tmp"]
        assert tmp is not None
    spill_gpq = None
    if needs_mulx and sc.get("spill") is not None:
        spill_gpq = table[sc["spill"]][RDX_IX]
    pres_dst = pres_left = pres_right = pres_stack = False
    right_gpq = list(table[right[1]]) if (not lit and right[0] == "gpq") else None     # by-value copy (RightMulArg)
    if needs_mulx:
        if table[dst][RDX_IX] == "rdx":
            pres_dst = True
        if pres_dst:
            if tmp != dst:
                tmp, dst = dst, tmp
                pres_dst = False
            else:
                if spill_gpq:
                    table[dst][RDX_IX] = spill_gpq
                else:
                    m.push("rbx")
                    table[dst][RDX_IX] = "rbx"
        else:
            if left[0] == "gpq" and table[left[1]][RDX_IX] == "rdx":
                if tmp != dst:
                    spill_gpq = table[tmp][RDX_IX]
                pres_left = True
                if spill_gpq:
                    m.mov(spill_gpq, "rdx")
                    table[left[1]][RDX_IX] = spill_gpq
                else:
                    m.push("rbx")
                    m.mov("rbx", "rdx")
                    table[left[1]][RDX_IX] = "rbx"
            if right_gpq is not None and wc > RDX_IX:
                if right_gpq[RDX_IX] == "rdx":
                    pres_right = not pres_left
                    if pres_right:
                        m.push("rbx")
                        m.mov("rbx", "rdx")
                    right_gpq[RDX_IX] = spill_gpq if spill_gpq else "rbx"
            if not pres_left and not pres_right and sc.get("volatile_live"):
                pres_stack = True
                if spill_gpq:
                    m.mov(spill_gpq, "rdx")
                else:
                    m.push("rdx")
    dst_gpq = table[dst]
    left_op = table[left[1]] if left[0] == "gpq" else Mem("L")
    emit_tmp = [None, None, None]
    if tmp != dst:
        n = 0
        for i in range(4):
            if n >= wc - 1:
                break
            if i != RDX_IX:
                emit_tmp[n] = table[tmp][i]
                n += 1
    else:
        n = wc
        i = 0
        while n < 4 and i < wc - 1:
            emit_tmp[i] = dst_gpq[n]
            n += 1
            i += 1
    r_op = right if lit else (right_gpq if right_gpq is not None else Mem("R"))
    MulEmitter(bit_size, m, left_op, r_op, dst_gpq, emit_tmp).emit()
    if bit_size & 31:
        mask = (1 << (bit_size & 63)) - 1
        if mask.bit_length() <= 32:
            m.and_(R32(dst_gpq[wc - 1]), mask)
        else:
            m.mov("rax", mask)
            m.and_(dst_gpq[wc - 1], "rax")
    for i in range(wc, 4):
        m.xor_zero(dst_gpq[i])
    assert pres_stack + pres_dst + pres_left + pres_right <= 1
    if pres_stack:
        if spill_gpq:
            m.mov("rdx", spill_gpq)
        else:
            m.pop("rdx")
    elif pres_dst:
        if spill_gpq:
            m.mov("rdx", spill_gpq)
        else:
            m.mov("rdx", "rbx")
            m.pop("rbx")
        dst_gpq[RDX_IX] = "rdx"
    elif pres_left:
        if spill_gpq:
            m.mov("rdx", spill_gpq)
        else:
            m.mov("rdx", "rbx")
            m.pop("rbx")
        table[left[1]][RDX_IX] = "rdx"
    elif pres_right:
        if spill_gpq:
            m.mov("rdx", spill_gpq)
        else:
            m.mov("rdx", "rbx")
            m.pop("rbx")
    return dst_gpq


# ------------------------------------------------------------------ specification (schoolbook over the same products)
def spec_mul(l, r, bit_size):
    """l, r: lists of four 64-bit terms. returns four limbs of (l*r) mod 2^bit_size"""
    acc = BitVecVal(0, 256)
    for i in range(4):
        for j in range(4 - i):
            lo, hi = mul_lo(l[i], r[j]), mul_hi(l[i], r[j])
            acc = acc + (ZeroExt(192, lo) << (64 * (i + j))) + (ZeroExt(192, hi) << (64 * (i + j + 1)) if i + j < 3 else 0)
    if bit_size < 256:
        acc = acc & BitVecVal((1 << bit_size) - 1, 256)
    return acc


def spec_rows(l, r, bit_size, rax_terms):
    """sum over literal/register words r_j of (row_j << 64 j) mod 2^bit_size, rows as the emitter composes them"""
    wc = div64_ceil(bit_size)
    acc = BitVecVal(0, 256)
    for j in range(wc):
        rj = r[j]
        c = _const(rj)
        if c == 0:
            continue
        sub = bit_size - 64 * j
        n = div64_ceil(sub)
        if c == 1:
            limbs = list(l[:n])
        elif n > 1:
            limbs = row_limbs(l, rj, sub)
        else:
            limbs = [mul_lo(l[0], rj)]
        v = BitVecVal(0, 256)
        for k, t in enumerate(limbs):
            v = v | (ZeroExt(192, t) << (64 * k))
        acc = acc + (v << (64 * j))
    if bit_size < 256:
        acc = acc & BitVecVal((1 << bit_size) - 1, 256)
    return acc


def check_row(bit_size, left_kind, dst, value, results, label):
    """row lemma: the instructions of mul_with_bit_size_by_rax == schoolbook (l * rax) mod 2^bit_size"""
    global ROW_ABSTRACT
    ROW_ABSTRACT = False
    m = X86()
    for g in GPQ:
        for r in g:
            m.get(r)
    m.get("rax")
    if value is not None:
        m.set("rax", BitVecVal(value, 64))
    rax0 = m.get("rax")
    left = ["l0", "l1", "l2", "l3"] if left_kind == "gpq" else Mem("L")
    lv = [m.get(r) for r in left] if left_kind == "gpq" else [m.val(Mem("L", 8 * i)) for i in range(4)]
    n = div64_ceil(bit_size)
    mul_with_bit_size_by_rax(m, bit_size, dst[:n], left, value)
    got = BitVecVal(0, 256)
    for k in range(n):
        got = got | (ZeroExt(192, m.get(dst[k])) << (64 * k))
    want = spec_mul(lv, [rax0, BitVecVal(0, 64), BitVecVal(0, 64), BitVecVal(0, 64)], 256)
    has32 = bool(bit_size & 63) and (bit_size & 63) <= 32
    width = bit_size if (has32 or bit_size % 64 == 0) else 64 * n     # a non-32-bit partial top limb is masked later by the caller
    mask = BitVecVal((1 << width) - 1, 256)
    s = Solver()
    s.set("timeout", 300000)
    bad = [(got & mask) != (want & mask)]
    if has32:
        bad.append(Extract(63, 32, m.get(dst[n - 1])) != 0)
    if left_kind == "gpq":
        bad += [m.get(r) != lv[i] for i, r in enumerate(left)]
    s.add(Or(bad))
    r = s.check()
    if r != unsat:
        results.append((label, str(r), str(s.model())[:300] if r == sat else ""))
    return str(r)


def check_mul(bit_size, left, right, sc, results, label):
    global ROW_ABSTRACT
    ROW_ABSTRACT = True
    m = X86()
    for g in GPQ:
        for r in g:
            m.get(r)
    m.get("rbx")
    init = dict(m.reg)
    lvals = [init[r] for r in GPQ[left[1]]] if left[0] == "gpq" else [m.val(Mem("L", 8 * i)) for i in range(4)]
    if isinstance(right, int):
        rvals = [BitVecVal((right >> (64 * i)) & M64, 64) for i in range(4)]
    elif right[0] == "gpq":
        rvals = [init[r] for r in GPQ[right[1]]]
    else:
        rvals = [m.val(Mem("R", 8 * i)) for i in range(4)]
    try:
        dst = mul_with_bit_size(m, bit_size, left, right, sc)
    except AssertionError as e:
        results.append((label, "model-assert: %s" % e))
        return "assert"
    got = Concat(m.get(dst[3]), m.get(dst[2]), m.get(dst[1]), m.get(dst[0]))
    want = spec_rows(lvals, rvals, bit_size, None)
    s = Solver()
    s.set("timeout", 120000)
    bad = [got != want]
    if left[0] == "gpq":
        bad += [m.get(r) != init[r] for r in GPQ[left[1]]]
    if not isinstance(right, int) and right[0] == "gpq":
        bad += [m.get(r) != init[r] for r in GPQ[right[1]]]
    if sc.get("volatile_live"):
        bad += [m.get(r) != init[r] for r in GPQ[2]]
    bad.append(m.get("rbx") != init["rbx"])
    if m.stack:
        results.append((label, "unbalanced push/pop"))
        return "sat"
    s.add(Or(bad))
    r = s.check()
    if r != unsat:
        results.append((label, str(r), str(s.model())[:300] if r == sat else ""))
    return str(r)


def scenarios(left_gpq, right_kind, need_tmp):
    """all register assignments the allocator can produce with three general registers"""
    out = []
    lefts = [("gpq", i) for i in range(3)] if left_gpq else [("mem",)]
    if left_gpq == "both":
        lefts = [("gpq", i) for i in range(3)] + [("mem",)]
    for left in lefts:
        rights = [None]
        if right_kind == "gpq":
            rights = [("gpq", i) for i in range(3)]
        elif right_kind == "mem":
            rights = [("mem",)]
        for right in rights:
            used = set()
            if left[0] == "gpq":
                used.add(left[1])
            if right and right[0] == "gpq":
                used.add(right[1])
            for dst in range(3):
                if dst in used:
                    continue
                tmps = [None]
                if need_tmp:
                    tmps = [t for t in range(3) if t not in used and t != dst]
                    if not tmps:
                        continue
                for tmp in tmps:
                    u2 = used | {dst} | ({tmp} if tmp is not None else set())
                    free = [r for r in range(3) if r not in u2]
                    for spill in [None] + free:
                        # is_live(rdx_general_reg, live) (emitter.cpp:1258): true when the volatile register is held by an
                        # element on the stack or by a member of the live tuple.  mul_mod2 passes live = {b_elem}, so a
                        # right operand sitting in the volatile register always makes it live.
                        if right and right[0] == "gpq" and right[1] == 2:
                            vl = (True,)
                        elif 2 not in u2 and spill != 2:
                            vl = (False, True)
                        else:
                            vl = (False,)
                        for vlive in vl:
                            out.append((left, right, {"dst": dst, "tmp": tmp, "spill": spill, "volatile_live": vlive}))
    return out


# ------------------------------------------------------------------ emitter.cpp:4944 shift by literal (general reg / stack offset)
def shift_by_literal(m, kind, shift, value, dst_idx, in_place):
    table = [list(g) for g in GPQ]
    dword, bit = shift >> 6, shift & 63
    dst = table[dst_idx]
    if value[0] == "gpq":
        vg = table[value[1]]
        if kind == "SAR" and dword != 0:
            m.mov("rax", vg[3])
            m.sar("rax", 63)
        if in_place:
            for i in range(4 - dword):
                if kind == "SHL":
                    dst[3 - i], dst[3 - dword - i] = dst[3 - dword - i], dst[3 - i]
                else:
                    dst[i], dst[dword + i] = dst[dword + i], dst[i]
        else:
            for i in range(4 - dword):
                if kind == "SHL":
                    m.mov(dst[3 - i], vg[3 - dword - i])
                else:
                    m.mov(dst[i], vg[dword + i])
    else:
        if kind == "SAR" and dword != 0:
            m.mov("rax", Mem("V", 24))
            m.sar("rax", 63)
        for i in range(4 - dword):
            if kind == "SHL":
                m.mov(dst[3 - i], Mem("V", (3 - dword - i) << 3))
            else:
                m.mov(dst[i], Mem("V", (dword + i) << 3))
    for i in range(4 - dword, 4):
        if kind == "SHL":
            m.xor_zero(dst[3 - i])
        elif kind == "SHR":
            m.xor_zero(dst[i])
        else:
            m.mov(dst[i], "rax")
    if bit != 0:
        for i in range(3 - dword):
            if kind == "SHL":
                if not (NEG and i == 0):
                    m.shld(dst[3 - i], dst[3 - i - 1], bit)
                else:
                    m.shl(dst[3 - i], bit)
            else:
                m.shrd(dst[i], dst[i + 1], bit)
        if kind == "SHL":
            m.shl(dst[dword], bit)
        elif kind == "SHR":
            m.shr(dst[3 - dword], bit)
        elif dword == 0:
            m.sar(dst[3], bit)
        else:
            m.shrd(dst[3 - dword], "rax", bit)
    return dst


def check_shift(kind, shift, results):
    n = 0
    for value, dst_idx, in_place in ((("gpq", 0), 0, True), (("gpq", 0), 1, False), (("gpq", 2), 2, True),
                                     (("gpq", 2), 0, False), (("mem",), 1, False), (("mem",), 2, False)):
        m = X86()
        for g in GPQ:
            for r in g:
                m.get(r)
        init = dict(m.reg)
        v = [init[r] for r in GPQ[value[1]]] if value[0] == "gpq" else [m.val(Mem("V", 8 * i)) for i in range(4)]
        x = Concat(v[3], v[2], v[1], v[0])
        dst = shift_by_literal(m, kind, shift, value, dst_idx, in_place)
        got = Concat(m.get(dst[3]), m.get(dst[2]), m.get(dst[1]), m.get(dst[0]))
        want = {"SHL": x << shift, "SHR": LShR(x, shift), "SAR": x >> shift}[kind]
        s = Solver()
        bad = [got != want]
        if value[0] == "gpq" and not in_place:       # a live source must survive
            bad += [m.get(r) != init[r] for r in GPQ[value[1]]]
        s.add(Or(bad))
        r = s.check()
        n += 1
        if r != unsat:
            results.append(("%s by %d %s dst=%d in_place=%s" % (kind, shift, value, dst_idx, in_place), str(r)))
    return n


# ------------------------------------------------------------------ emitter.cpp:4555 signextend by literal index
def signextend_by_int8(m, ix, src, dst_idx, in_place):
    table = [list(g) for g in GPQ]
    sri, sro = ix // 8, ix % 8
    dst = table[dst_idx]
    dsr = dst[sri]
    if src[0] == "gpq":
        sg = table[src[1]]
        ssr = sg[sri]
        if not in_place:
            for i in range(sri):
                m.mov(dst[i], sg[i])
        if sro == 0:
            m.set(dsr, SignExt(56, Extract(7, 0, m.get(ssr))))
        elif sro == 1:
            m.movsx16(dsr, ssr)
        elif sro == 3:
            m.set(dsr, SignExt(32, Extract(31, 0, m.get(ssr))))
        elif sro == 7:
            if not in_place:
                m.mov(dsr, ssr)
        else:
            if not in_place:
                m.mov(dsr, ssr)
            m.shl(dsr, (7 - sro) * 8)
            m.sar(dsr, (7 - sro) * 8)
    else:
        for i in range(sri):
            m.mov(dst[i], Mem("V", 8 * i))
        sm = Mem("V", 8 * sri)
        if sro == 0:
            m.set(dsr, SignExt(56, Extract(7, 0, m.val(sm))))
        elif sro == 1:
            m.movsx16(dsr, sm)
        elif sro == 3:
            m.set(dsr, SignExt(32, Extract(31, 0, m.val(sm))))
        elif sro == 7:
            m.mov(dsr, sm)
        else:
            m.mov(dsr, sm)
            m.shl(dsr, (7 - sro) * 8)
            m.sar(dsr, (7 - sro) * 8)
    reg_ix = sri + 1
    if reg_ix < 4:
        ones = dst[reg_ix]
        m.mov(ones, dsr)
        m.sar(ones, 63 if not NEG else 62)
        reg_ix += 1
        while reg_ix < 4:
            m.mov(dst[reg_ix], ones)
            reg_ix += 1
    return dst


def check_signextend(ix, results):
    n = 0
    for src, dst_idx, in_place in ((("gpq", 0), 0, True), (("gpq", 0), 1, False), (("gpq", 2), 2, True),
                                   (("gpq", 1), 2, False), (("mem",), 0, False), (("mem",), 2, False)):
        m = X86()
        for g in GPQ:
            for r in g:
                m.get(r)
        init = dict(m.reg)
        v = [init[r] for r in GPQ[src[1]]] if src[0] == "gpq" else [m.val(Mem("V", 8 * i)) for i in range(4)]
        x = Concat(v[3], v[2], v[1], v[0])
        dst = signextend_by_int8(m, ix, src, dst_idx, in_place)
        got = Concat(m.get(dst[3]), m.get(dst[2]), m.get(dst[1]), m.get(dst[0]))
        bit = 8 * ix + 7
        want = SignExt(255 - bit, Extract(bit, 0, x))
        s = Solver()
        bad = [got != want]
        if src[0] == "gpq" and not in_place:
            bad += [m.get(r) != init[r] for r in GPQ[src[1]]]
        s.add(Or(bad))
        r = s.check()
        n += 1
        if r != unsat:
            results.append(("signextend ix=%d %s dst=%d in_place=%s" % (ix, src, dst_idx, in_place), str(r)))
    return n


def main():
    t0 = time.time()
    here = os.path.dirname(os.path.abspath(__file__))
    sites = json.load(open(os.path.join(here, "..", "results", "monad_emitter_sites.PoolManager.json")))["sites"]
    lits = sorted({int(s["detail"]["literal"], 16) for s in sites if s["op"] == "MUL" and s["emitter_path"].startswith("mul_with_bit_size")})
    report = {"negctl": NEG, "mul_literal": {}, "mul_mod2": {}, "shift": {}, "signextend": {}, "failures": []}
    fails = report["failures"]
    # --- row lemmas: every (sub_size, rax value) the compositions below use, left in registers and in memory,
    #     destination limbs in every order the allocator can hand out (distinct registers, rdx never a destination)
    rows = set()
    for lit in lits:
        for j in range(4):
            w = (lit >> (64 * j)) & M64
            if w not in (0, 1) and 256 - 64 * j > 64:
                rows.add((256 - 64 * j, w))
    rows |= {(96, None), (128, None)}
    report["row_lemma"] = {}
    dsts = [["r12", "r13", "r14", "r15"], ["r8", "r9", "r10", "r11"], ["rcx", "rsi", "rbx", "rdi"], ["rcx", "rsi", "rdi", "r9"]]
    for (sub, w) in sorted(rows, key=lambda t: (t[0], -1 if t[1] is None else t[1])):
        res = {}
        for lk in ("gpq", "mem"):
            for d in dsts:
                r = check_row(sub, lk, d, w, fails, "ROW sub=%d rax=%s left=%s dst=%s" % (sub, w if w is None else hex(w), lk, d))
                res[r] = res.get(r, 0) + 1
        report["row_lemma"]["%d|%s" % (sub, "generic" if w is None else hex(w))] = res
        print("ROW  sub_size %3d rax=%-20s %s (%.0fs)" % (sub, "generic" if w is None else hex(w), res, time.time() - t0), flush=True)
    # --- MUL by literal (bit size 256): composition of rows
    for lit in lits:
        nz = [((lit >> (64 * i)) & M64) != 0 for i in range(4)]
        need_tmp = sum(nz) > 1
        scs = scenarios("both" if not need_tmp else True, None, need_tmp)
        res = {"unsat": 0, "sat": 0, "unknown": 0, "assert": 0}
        for left, _, sc in scs:
            r = check_mul(256, left, lit, sc, fails, "MUL literal %s left=%s sc=%s" % (hex(lit), left, sc))
            res[r] = res.get(r, 0) + 1
        report["mul_literal"][hex(lit)] = res
        print("MUL x %-36s scenarios %3d  %s  (%.0fs)" % (hex(lit), len(scs), res, time.time() - t0), flush=True)
    # --- MULMOD by 2^96 / 2^128 (right operand in a register or in memory; left forced into a register)
    for exp in (96, 128):
        for rk in ("gpq", "mem"):
            scs = scenarios(True, rk, False)
            res = {"unsat": 0, "sat": 0, "unknown": 0, "assert": 0}
            for left, right, sc in scs:
                r = check_mul(exp, left, right, sc, fails, "MULMOD 2^%d left=%s right=%s sc=%s" % (exp, left, right, sc))
                res[r] = res.get(r, 0) + 1
            report["mul_mod2"]["2^%d right=%s" % (exp, rk)] = res
            print("MULMOD 2^%-3d right=%s scenarios %3d  %s  (%.0fs)" % (exp, rk, len(scs), res, time.time() - t0), flush=True)
    # --- shifts by literal: every count 1..255 (covers the 13 SHL / 26 SHR / 3 SAR counts of the bytecode)
    for kind in ("SHL", "SHR", "SAR"):
        n = 0
        before = len(fails)
        for sh in range(1, 256):
            n += check_shift(kind, sh, fails)
        report["shift"][kind] = {"proofs": n, "failed": len(fails) - before}
        print("%s by literal 1..255: %d proofs, %d failed (%.0fs)" % (kind, n, len(fails) - before, time.time() - t0), flush=True)
    # --- signextend by literal index 0..30 (bytecode uses 1, 2, 15)
    n = 0
    before = len(fails)
    for ix in range(0, 31):
        n += check_signextend(ix, fails)
    report["signextend"] = {"proofs": n, "failed": len(fails) - before}
    print("SIGNEXTEND by literal ix 0..30: %d proofs, %d failed (%.0fs)" % (n, len(fails) - before, time.time() - t0), flush=True)
    report["failures"] = [list(map(str, f)) for f in fails[:40]]
    report["n_failures"] = len(fails)
    report["seconds"] = round(time.time() - t0, 1)
    json.dump(report, open(os.path.join(here, "..", "results", "z3_monad_emitter%s.json" % ("_negctl" if NEG else "")), "w"), indent=1)
    print("TOTAL failures:", len(fails))
    for f in fails[:6]:
        print("  FAIL", str(f)[:400])


main()
