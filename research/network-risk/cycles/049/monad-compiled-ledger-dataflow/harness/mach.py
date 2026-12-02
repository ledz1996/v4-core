"""Symbolic x86-64 machine over z3 bit-vectors for the Monad emitter port of cycle 049
(unit monad-compiled-ledger-dataflow).

Started from research/network-risk/cycles/048/monad-compiled-guards/harness/x86sym.py (reread line by line; the
integer instructions add/adc/sub/sbb/cmp/and/or/xor/not/test/mov/lea are kept with the same Intel-SDM semantics).
Changed or added here:
  * movbe really swaps bytes (cycle 048 treated it as a plain move);
  * AVX2 instructions used by the bitwise, memory and literal paths: vmovaps/vmovups, vpand/vpor/vpxor, vpcmpeqd,
    vmovd, vmovq, vpermq, vpshufb, vptest, vzeroupper;
  * pointer values: `lea` of a memory operand yields a tagged address constant, so a marshalled argument can be
    traced back to the region and byte offset it points at;
  * writes to rbx (context), rbp (EVM stack base) or rsp are recorded as violations;
  * a memory operand may carry a base-register snapshot; an access after the base register changed is a violation.

Memory is a set of disjoint regions of 64-bit cells keyed by (region, byte offset).  The emitter only ever makes
8-byte (or 4-byte) accesses at fixed offsets and 16/32-byte AVX accesses that are whole multiples of cells.
"""
from z3 import *

M64 = (1 << 64) - 1
W256 = (1 << 256) - 1
_fresh = [0]


def fresh(name, bits):
    _fresh[0] += 1
    return BitVec("%s!%d" % (name, _fresh[0]), bits)


def b2bv(c):
    return If(c, BitVecVal(1, 1), BitVecVal(0, 1))


def limbs(v):
    return [Extract(64 * i + 63, 64 * i, v) for i in range(4)]


def cat(ls):
    return Concat(ls[3], ls[2], ls[1], ls[0])


def bswap(v):
    n = v.size() // 8
    return Concat(*[Extract(8 * i + 7, 8 * i, v) for i in range(n)])


class Mem:
    def __init__(self, base, off=0, size=8, basereg=None, baseterm=None):
        self.base, self.off, self.size = base, off, size
        self.basereg, self.baseterm = basereg, baseterm

    def add(self, d):
        return Mem(self.base, self.off + d, self.size, self.basereg, self.baseterm)

    def sized(self, n):
        return Mem(self.base, self.off, n, self.basereg, self.baseterm)

    def __repr__(self):
        return "%s[%s%+d]" % ({1: "byte", 4: "dword", 8: "qword", 16: "xmmword", 32: "ymmword"}.get(self.size, "?"), self.base, self.off)


class R32:
    def __init__(self, r):
        self.r = r

    def __repr__(self):
        return self.r + "d"


class Y:
    def __init__(self, i):
        self.i = i

    def __repr__(self):
        return "ymm%d" % self.i


class Xm:
    def __init__(self, i):
        self.i = i

    def __repr__(self):
        return "xmm%d" % self.i


class Label:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return "@" + self.name


PROTECTED = ("rbx", "rbp", "rsp")


class X86:
    def __init__(self):
        self.reg, self.mem, self.ymm = {}, {}, {}
        self.cf = self.zf = self.sf = self.of = None
        self.trace = []                 # (mnemonic, operands repr)
        self.violations = []
        self.branches = []              # (mnemonic, label, condition)
        self.ptr = {}                   # z3 ast id -> (region, off)
        self.calls = []                 # snapshots taken at `call`
        self.neg = None                 # planted fault (negative controls)

    # ---------------------------------------------------------------- operands
    def get(self, r):
        if r not in self.reg:
            self.reg[r] = BitVec("init_" + r, 64)
        return self.reg[r]

    def cell(self, region, off):
        k = (region, off)
        if k not in self.mem:
            self.mem[k] = BitVec("mem_%s_%d" % k, 64)
        return self.mem[k]

    def _chk(self, m):
        if m.basereg is not None and not self.get(m.basereg).eq(m.baseterm):
            self.violations.append("memory operand %r used after %s changed" % (m, m.basereg))

    def val(self, op):
        if isinstance(op, str):
            return self.get(op)
        if isinstance(op, R32):
            return ZeroExt(32, Extract(31, 0, self.get(op.r)))
        if isinstance(op, Mem):
            self._chk(op)
            v = self.cell(op.base, op.off)
            if op.size == 4:
                return ZeroExt(32, Extract(31, 0, v))
            assert op.size == 8, op
            return v
        if isinstance(op, int):
            return BitVecVal(op & M64, 64)
        return op

    def setr(self, dst, v):
        v = simplify(v)
        if isinstance(dst, R32):
            if dst.r in PROTECTED:
                self.violations.append("write to " + dst.r)
            self.reg[dst.r] = simplify(ZeroExt(32, Extract(31, 0, v)))
        elif isinstance(dst, Mem):
            self._chk(dst)
            assert dst.size == 8, dst
            self.mem[(dst.base, dst.off)] = v
        else:
            if dst in PROTECTED:
                self.violations.append("write to " + dst)
            self.reg[dst] = v

    def yget(self, i):
        if i not in self.ymm:
            self.ymm[i] = BitVec("init_ymm%d" % i, 256)
        return self.ymm[i]

    def yset(self, i, v):
        self.ymm[i] = simplify(v)

    def mem256(self, m):
        self._chk(m)
        return cat([self.cell(m.base, m.off + 8 * i) for i in range(4)])

    def setmem256(self, m, v):
        self._chk(m)
        for i, l in enumerate(limbs(v)):
            self.mem[(m.base, m.off + 8 * i)] = simplify(l)

    def _ins(self, name, *ops):
        self.trace.append((name, ", ".join(repr(o) if not isinstance(o, (BitVecRef, int)) else ("imm" if isinstance(o, BitVecRef) else hex(o & M64)) for o in ops)))

    def _logic_flags(self, res, bits=64):
        self.cf = BitVecVal(0, 1)
        self.of = BitVecVal(0, 1)
        self.zf = b2bv(Extract(bits - 1, 0, res) == 0)
        self.sf = Extract(bits - 1, bits - 1, res)

    # ---------------------------------------------------------------- moves
    def mov(self, dst, src):
        self._ins("mov", dst, src)
        v = self.val(src)
        self.setr(dst, v)
        # pointer tag follows the value
    def movbe(self, dst, src):
        self._ins("movbe", dst, src)
        if isinstance(dst, R32) or (isinstance(src, Mem) and src.size == 4) or isinstance(src, R32):
            v = Extract(31, 0, self.val(src))
            r = ZeroExt(32, bswap(v))
            if self.neg == "nobswap":
                r = ZeroExt(32, v)
            if isinstance(dst, Mem):
                raise AssertionError("32-bit movbe store not used by the emitter")
            self.setr(dst, r)
        else:
            v = self.val(src)
            self.setr(dst, v if self.neg == "nobswap" else bswap(v))

    def lea(self, dst, m):
        self._ins("lea", dst, m)
        if isinstance(m, Mem):
            a = BitVec("&%s%+d" % (m.base, m.off), 64)
            self.ptr[a.get_id()] = (m.base, m.off)
            self.setr(dst, a)
        else:
            self.setr(dst, self.val(m))        # lea r, [r' + disp] given as a term

    def cond(self, cc):
        cf, zf, sf, of = self.cf == 1, self.zf == 1, self.sf == 1, self.of == 1
        return {"b": cf, "ae": Not(cf), "a": And(Not(cf), Not(zf)), "be": Or(cf, zf),
                "l": sf != of, "ge": sf == of, "g": And(Not(zf), sf == of), "le": Or(zf, sf != of),
                "e": zf, "ne": Not(zf), "z": zf, "nz": Not(zf), "c": cf, "nc": Not(cf)}[cc]

    def jcc(self, cc, label):
        self._ins("j" + cc, label)
        self.branches.append(("j" + cc, label.name, simplify(self.cond(cc))))

    def jnz(self, label):
        self.jcc("nz", label)

    def jae(self, label):
        self.jcc("ae", label)

    def jmp(self, label):
        self._ins("jmp", label)
        self.branches.append(("jmp", label.name, BoolVal(True)))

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
        self._ins("cmp", a, b)
        bits = 32 if (isinstance(a, Mem) and a.size == 4) or isinstance(a, R32) or isinstance(b, R32) else 64
        self._sub(self.val(a), self.val(b), BitVecVal(0, 1), bits)

    def sub(self, dst, src):
        self._ins("sub", dst, src)
        self.setr(dst, self._sub(self.val(dst), self.val(src), BitVecVal(0, 1)))

    def sbb(self, dst, src):
        self._ins("sbb", dst, src)
        assert self.cf is not None, "sbb reads an undefined carry"
        self.setr(dst, self._sub(self.val(dst), self.val(src), self.cf))

    def add(self, dst, src):
        self._ins("add", dst, src)
        self.setr(dst, self._add(self.val(dst), self.val(src), BitVecVal(0, 1)))

    def adc(self, dst, src):
        self._ins("adc", dst, src)
        assert self.cf is not None, "adc reads an undefined carry"
        self.setr(dst, self._add(self.val(dst), self.val(src), self.cf))

    def or_(self, dst, src):
        self._ins("or", dst, src)
        r = self.val(dst) | self.val(src)
        self.setr(dst, r)
        self._logic_flags(r)

    def xor_(self, dst, src):
        self._ins("xor", dst, src)
        r = self.val(dst) ^ self.val(src)
        self.setr(dst, r)
        self._logic_flags(self.val(dst), 32 if isinstance(dst, R32) else 64)

    def and_(self, dst, src):
        self._ins("and", dst, src)
        r = self.val(dst) & self.val(src)
        self.setr(dst, r)
        self._logic_flags(self.val(dst), 32 if isinstance(dst, R32) else 64)

    def not_(self, dst):
        self._ins("not", dst)
        self.setr(dst, ~self.val(dst))

    def test(self, a, b):
        self._ins("test", a, b)
        self._logic_flags(self.val(a) & self.val(b))

    # ---------------------------------------------------------------- AVX2 (no eflags except vptest)
    def _vsrc(self, s):
        if isinstance(s, Y):
            return self.yget(s.i)
        if isinstance(s, Mem):
            return self.mem256(s)
        return s

    def vmovaps(self, dst, src):
        self._vmov("vmovaps", dst, src)

    def vmovups(self, dst, src):
        self._vmov("vmovups", dst, src)

    def _vmov(self, name, dst, src):
        self._ins(name, dst, src)
        if isinstance(dst, Y):
            self.yset(dst.i, self._vsrc(src))
        elif isinstance(dst, Xm):
            assert isinstance(src, Mem)          # 16-byte load, upper lane zeroed
            self._chk(src)
            lo = Concat(self.cell(src.base, src.off + 8), self.cell(src.base, src.off))
            self.yset(dst.i, ZeroExt(128, lo))
        else:
            assert isinstance(dst, Mem) and isinstance(src, Y)
            self.setmem256(dst, self.yget(src.i))

    def _vbin(self, name, f, dst, a, b):
        self._ins(name, dst, a, b)
        assert isinstance(dst, Y) and isinstance(a, Y)
        self.yset(dst.i, f(self.yget(a.i), self._vsrc(b)))

    def vpand(self, dst, a, b):
        self._vbin("vpand", lambda x, y: x & y, dst, a, b)

    def vpor(self, dst, a, b):
        self._vbin("vpor", lambda x, y: x | y, dst, a, b)

    def vpxor(self, dst, a, b):
        self._vbin("vpxor", lambda x, y: x ^ y, dst, a, b)

    def vpcmpeqd(self, dst, a, b):
        self._ins("vpcmpeqd", dst, a, b)
        assert a.i == b.i, "only the all-ones idiom is used"
        if isinstance(dst, Y):
            self.yset(dst.i, BitVecVal(W256, 256))
        else:
            self.yset(dst.i, BitVecVal((1 << 128) - 1, 256))

    def vmovd(self, dst, src):
        self._ins("vmovd", dst, src)
        if isinstance(dst, Xm):
            self.yset(dst.i, ZeroExt(224, Extract(31, 0, self.val(src))))
        else:                                    # vmovd r32, xmm
            assert isinstance(dst, R32) and isinstance(src, Xm)
            self.setr(dst, ZeroExt(32, Extract(31, 0, self.yget(src.i))))

    def vmovq(self, dst, src):
        self._ins("vmovq", dst, src)
        if isinstance(dst, Xm):
            self.yset(dst.i, ZeroExt(192, self.val(src)))
        else:                                    # vmovq r64, xmm
            assert isinstance(src, Xm)
            self.setr(dst, Extract(63, 0, self.yget(src.i)))

    def vpermq(self, dst, src, imm):
        self._ins("vpermq", dst, src, imm)
        q = limbs(self._vsrc(src))
        self.yset(dst.i, cat([q[(imm >> (2 * i)) & 3] for i in range(4)]))

    def vpshufb(self, dst, a, maskmem):
        """mask is read from memory cells that must hold concrete constants"""
        self._ins("vpshufb", dst, a, maskmem)
        src = self.yget(a.i)
        mask = simplify(self.mem256(maskmem))
        assert is_bv_value(mask), "vpshufb mask must be a constant"
        mv = mask.as_long()
        out = []
        for lane in range(2):
            for i in range(16):
                mb = (mv >> (8 * (16 * lane + i))) & 0xff
                if mb & 0x80:
                    out.append(BitVecVal(0, 8))
                else:
                    k = 16 * lane + (mb & 15)
                    out.append(Extract(8 * k + 7, 8 * k, src))
        self.yset(dst.i, Concat(*reversed(out)))

    def vptest(self, a, b):
        self._ins("vptest", a, b)
        x, y = self._vsrc(a), self._vsrc(b)
        self.zf = b2bv((x & y) == 0)
        self.cf = b2bv((~x & y) == 0)
        self.sf = BitVecVal(0, 1)
        self.of = BitVecVal(0, 1)

    def vzeroupper(self):
        self._ins("vzeroupper")
        for i in range(16):
            self.yset(i, ZeroExt(128, Extract(127, 0, self.yget(i))))

    def call(self, target):
        self._ins("call", target)
        self.calls.append(dict(target=target, reg=dict(self.reg), mem=dict(self.mem)))

    def bind(self, label):
        self._ins("bind", label)
