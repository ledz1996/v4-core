"""Small symbolic x86-64 machine over z3 bit-vectors: the instructions the Monad emitter uses for comparisons,
non-literal shifts and BYTE.  Flag semantics follow the Intel SDM instruction pages (CF, ZF, SF, OF only; AF/PF are
never read by the emitter).  A flag that an instruction leaves *undefined* is replaced by a fresh unconstrained
bit, so a proof cannot rely on it.

Every instruction is appended to `trace` as (mnemonic, writes_flags).  When `flags_live` is set, an instruction
that writes or undefines flags is recorded in `clobbers` (the deferred-comparison proofs assert the list is empty).
"""
from z3 import *

M64 = (1 << 64) - 1
_fresh = [0]


def fresh(name, bits):
    _fresh[0] += 1
    return BitVec("%s!%d" % (name, _fresh[0]), bits)


def b2bv(c):
    return If(c, BitVecVal(1, 1), BitVecVal(0, 1))


class Mem:
    """memory operand: region name + byte offset (regions are disjoint arrays of bytes or 64-bit cells)"""

    def __init__(self, base, off=0, size=8):
        self.base, self.off, self.size = base, off, size

    def add(self, d):
        return Mem(self.base, self.off + d, self.size)

    def __repr__(self):
        return "[%s%+d]" % (self.base, self.off)


class R32:
    def __init__(self, r):
        self.r = r

    def __repr__(self):
        return self.r + "d"


class X86:
    def __init__(self):
        self.reg, self.mem, self.ymm = {}, {}, {}
        self.cf = self.zf = self.sf = self.of = None
        self.trace, self.clobbers = [], []
        self.flags_live = False
        self.stack = []

    # ---------------------------------------------------------------- operands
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

    def setr(self, dst, v):
        if isinstance(dst, R32):
            self.reg[dst.r] = simplify(ZeroExt(32, Extract(31, 0, v)))
        elif isinstance(dst, Mem):
            self.mem[(dst.base, dst.off)] = simplify(v)
        else:
            self.reg[dst] = simplify(v)

    def yget(self, y):
        if y not in self.ymm:
            self.ymm[y] = BitVec("init_ymm%s" % y, 256)
        return self.ymm[y]

    def yset(self, y, v):
        self.ymm[y] = simplify(v)

    # ---------------------------------------------------------------- bookkeeping
    def _ins(self, name, writes_flags):
        self.trace.append((name, writes_flags))
        if writes_flags and self.flags_live:
            self.clobbers.append(name)

    def _logic_flags(self, res, bits=64):
        self.cf = BitVecVal(0, 1)
        self.of = BitVecVal(0, 1)
        self.zf = b2bv(Extract(bits - 1, 0, res) == 0)
        self.sf = Extract(bits - 1, bits - 1, res)

    def _undef_flags(self):
        self.cf, self.zf, self.sf, self.of = fresh("ucf", 1), fresh("uzf", 1), fresh("usf", 1), fresh("uof", 1)

    # ---------------------------------------------------------------- flag-neutral instructions
    def mov(self, dst, src):
        self._ins("mov", False)
        self.setr(dst, self.val(src))

    def movbe(self, dst, src):
        self._ins("movbe", False)
        self.setr(dst, self.val(src))        # byte order irrelevant for the proofs that use it (flag survival)

    def lea(self, dst, v):
        self._ins("lea", False)
        self.setr(dst, self.val(v))

    def movzx8(self, dst, src):
        self._ins("movzx", False)
        self.setr(dst, ZeroExt(56, Extract(7, 0, self.val(src))))

    def push(self, r):
        self._ins("push", False)
        self.stack.append(self.get(r))

    def pop(self, r):
        self._ins("pop", False)
        self.setr(r, self.stack.pop())

    def cond(self, cc):
        cf, zf, sf, of = self.cf == 1, self.zf == 1, self.sf == 1, self.of == 1
        return {"b": cf, "ae": Not(cf), "a": And(Not(cf), Not(zf)), "be": Or(cf, zf),
                "l": sf != of, "ge": sf == of, "g": And(Not(zf), sf == of), "le": Or(zf, sf != of),
                "e": zf, "ne": Not(zf), "z": zf, "nz": Not(zf), "c": cf, "nc": Not(cf)}[cc]

    def setcc(self, cc, dst="rax"):
        self._ins("set" + cc, False)
        old = self.get(dst)
        self.setr(dst, Concat(Extract(63, 8, old), If(self.cond(cc), BitVecVal(1, 8), BitVecVal(0, 8))))

    def cmov(self, cc, dst, src):
        self._ins("cmov" + cc, False)
        c = self.cond(cc)
        if isinstance(dst, R32):
            # a 32-bit cmov zero-extends the destination whether or not the move happens
            self.setr(dst, If(c, self.val(src), self.val(dst)))
        else:
            self.setr(dst, If(c, self.val(src), self.val(dst)))

    def shlx(self, dst, src, cnt):
        self._ins("shlx", False)
        self.setr(dst, self.val(src) << (self.val(cnt) & 63))

    def shrx(self, dst, src, cnt):
        self._ins("shrx", False)
        self.setr(dst, LShR(self.val(src), self.val(cnt) & 63))

    def sarx(self, dst, src, cnt):
        self._ins("sarx", False)
        self.setr(dst, self.val(src) >> (self.val(cnt) & 63))

    def not_(self, dst):
        self._ins("not", False)
        self.setr(dst, ~self.val(dst))

    # ---------------------------------------------------------------- arithmetic with flags
    def _sub(self, a, b, cin, bits=64):
        a, b = Extract(bits - 1, 0, a), Extract(bits - 1, 0, b)
        wide = ZeroExt(1, a) - ZeroExt(1, b) - ZeroExt(bits, cin)
        res = Extract(bits - 1, 0, wide)
        self.cf = Extract(bits, bits, wide)
        self.zf = b2bv(res == 0)
        self.sf = Extract(bits - 1, bits - 1, res)
        sw = SignExt(2, a) - SignExt(2, b) - ZeroExt(bits + 1, cin)
        self.of = b2bv(sw != SignExt(2, res))
        return res

    def _add(self, a, b, cin, bits=64):
        a, b = Extract(bits - 1, 0, a), Extract(bits - 1, 0, b)
        wide = ZeroExt(1, a) + ZeroExt(1, b) + ZeroExt(bits, cin)
        res = Extract(bits - 1, 0, wide)
        self.cf = Extract(bits, bits, wide)
        self.zf = b2bv(res == 0)
        self.sf = Extract(bits - 1, bits - 1, res)
        sw = SignExt(2, a) + SignExt(2, b) + ZeroExt(bits + 1, cin)
        self.of = b2bv(sw != SignExt(2, res))
        return res

    def cmp(self, a, b):
        self._ins("cmp", True)
        self._sub(self.val(a), self.val(b), BitVecVal(0, 1))

    def sub(self, dst, src):
        self._ins("sub", True)
        self.setr(dst, self._sub(self.val(dst), self.val(src), BitVecVal(0, 1)))

    def sbb(self, dst, src):
        self._ins("sbb", True)
        assert self.cf is not None
        self.setr(dst, self._sub(self.val(dst), self.val(src), self.cf))

    def add(self, dst, src):
        self._ins("add", True)
        if isinstance(dst, R32):
            self.setr(dst, ZeroExt(32, self._add(self.val(dst), self.val(src), BitVecVal(0, 1), 32)))
        else:
            self.setr(dst, self._add(self.val(dst), self.val(src), BitVecVal(0, 1)))

    def adc(self, dst, src):
        self._ins("adc", True)
        self.setr(dst, self._add(self.val(dst), self.val(src), self.cf))

    def neg(self, dst):
        self._ins("neg", True)
        v = self.val(dst)
        self.setr(dst, self._sub(BitVecVal(0, 64), v, BitVecVal(0, 1)))

    def or_(self, dst, src):
        self._ins("or", True)
        r = self.val(dst) | self.val(src)
        self.setr(dst, r)
        self._logic_flags(r)

    def xor_(self, dst, src):
        self._ins("xor", True)
        r = self.val(dst) ^ self.val(src)
        self.setr(dst, r)
        self._logic_flags(self.val(dst), 32 if isinstance(dst, R32) else 64)

    def and_(self, dst, src):
        self._ins("and", True)
        r = self.val(dst) & self.val(src)
        self.setr(dst, r)
        self._logic_flags(self.val(dst), 32 if isinstance(dst, R32) else 64)

    def test(self, a, b):
        self._ins("test", True)
        if isinstance(a, R32):
            self._logic_flags(self.val(a) & self.val(b), 32)
        else:
            self._logic_flags(self.val(a) & self.val(b))

    def shr(self, dst, k):
        self._ins("shr", True)
        v = self.val(dst)
        self.setr(dst, LShR(v, k))
        self._undef_flags()
        self.zf = b2bv(self.val(dst) == 0)

    def shl(self, dst, k):
        self._ins("shl", True)
        self.setr(dst, self.val(dst) << k)
        self._undef_flags()

    def sar(self, dst, k):
        self._ins("sar", True)
        self.setr(dst, self.val(dst) >> k)
        self._undef_flags()

    def shld_cl(self, dst, src, cl="rcx"):
        self._ins("shld", True)
        c = self.get(cl) & 63
        d, s = self.val(dst), self.val(src)
        self.setr(dst, If(c == 0, d, (d << c) | LShR(s, 64 - c)))
        self._undef_flags()

    def shrd_cl(self, dst, src, cl="rcx"):
        self._ins("shrd", True)
        c = self.get(cl) & 63
        d, s = self.val(dst), self.val(src)
        self.setr(dst, If(c == 0, d, LShR(d, c) | (s << (64 - c))))
        self._undef_flags()

    # ---------------------------------------------------------------- AVX (never touch eflags, except vptest)
    def vptest(self, a, b):
        """a, b: 256-bit terms.  ZF = (a & b) == 0, CF = (~a & b) == 0, OF = SF = 0"""
        self._ins("vptest", True)
        self.zf = b2bv((a & b) == 0)
        self.cf = b2bv((~a & b) == 0)
        self.sf = BitVecVal(0, 1)
        self.of = BitVecVal(0, 1)

    def avx(self, name):
        self._ins(name, False)


def limbs(v):
    return [Extract(64 * i + 63, 64 * i, v) for i in range(4)]


def cat(ls):
    return Concat(ls[3], ls[2], ls[1], ls[0])
