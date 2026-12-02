"""Symbolic x86-64 + AVX2 machine over z3 bit-vectors, for the instructions the Monad emitter uses at the
ledger sites (integer add/sub/logic/shift/sign-extension, movbe, AVX2 logic, permutes, shuffles, blends,
compares, VEX loads/stores).  Written for cycle 050 after reading cycle 048's x86sym.py (CF/ZF/SF/OF
semantics follow the same Intel SDM pages; byte-addressable memory and the AVX set are new here).

Operands
  'rax', 'r12', ...         64-bit general register
  R(reg, bits)              sub-register view (bits 8, 16, 32); 32-bit writes zero-extend, 8/16 writes merge
  Imm(v)                    asmjit immediate: the encoder sign-extends a 32-bit immediate to 64 bits; an Imm
                            that does not fit int32 is only legal for `mov r64, imm64`, anything else raises
  M(base, off, size)        memory operand; memory is a dict (base, byte offset) -> 8-bit term, so loads and
                            stores of every width and alignment compose exactly
  Y(n) / X(n)               ymm / xmm register n; VEX-encoded writes to an xmm zero bits 255:128

Every executed instruction is appended to `trace` as (mnemonic, cite) where `cite` is the (function, ordinal)
tag the port passes; the transcription check compares these with the C++ text.
"""
from z3 import *

M64 = (1 << 64) - 1
_fresh = [0]


def fresh(name, bits):
    _fresh[0] += 1
    return BitVec("%s!%d" % (name, _fresh[0]), bits)


def b2bv(c):
    return If(c, BitVecVal(1, 1), BitVecVal(0, 1))


class R:
    def __init__(self, r, bits):
        self.r, self.bits = r, bits

    def __repr__(self):
        return "%s:%d" % (self.r, self.bits)


class Imm:
    def __init__(self, v):
        self.v = v

    def fits32(self):
        x = self.v & M64
        s = x - (1 << 64) if x >> 63 else x
        return -(1 << 31) <= s < (1 << 31)

    def __repr__(self):
        return "imm(%#x)" % self.v


class M:
    def __init__(self, base, off=0, size=8):
        self.base, self.off, self.size = base, off, size

    def add(self, d):
        return M(self.base, self.off + d, self.size)

    def sized(self, s):
        return M(self.base, self.off, s)

    def __repr__(self):
        return "[%s%+d]/%d" % (self.base, self.off, self.size)


class Y:
    def __init__(self, n):
        self.n = n

    def xmm(self):
        return X(self.n)

    def __eq__(self, o):
        return isinstance(o, Y) and o.n == self.n

    def __hash__(self):
        return hash(("y", self.n))

    def __repr__(self):
        return "ymm%d" % self.n


class X:
    def __init__(self, n):
        self.n = n

    def __repr__(self):
        return "xmm%d" % self.n


def lanes(v, w):
    n = v.size() // w
    return [Extract(w * i + w - 1, w * i, v) for i in range(n)]


def join(ls):
    return Concat(*reversed(ls)) if len(ls) > 1 else ls[0]


class Machine:
    def __init__(self, faults=()):
        self.reg, self.mem, self.ymm = {}, {}, {}
        self.cf = self.zf = self.sf = self.of = None
        self.ptr = {}
        self.mptr = {}
        self.trace = []
        self.faults = set(faults)
        self.cite = None

    # ------------------------------------------------------------------ state access
    def get(self, r):
        if r not in self.reg:
            self.reg[r] = BitVec("init_" + r, 64)
        return self.reg[r]

    def membyte(self, base, off):
        k = (base, off)
        if k not in self.mem:
            self.mem[k] = BitVec("mem_%s_%d" % k, 8)
        return self.mem[k]

    def load(self, m, size=None):
        size = size or m.size
        return join([self.membyte(m.base, m.off + i) for i in range(size)])

    def store(self, m, v, size=None):
        size = size or v.size() // 8
        for i in range(size):
            self.mem[(m.base, m.off + i)] = simplify(Extract(8 * i + 7, 8 * i, v))

    def yget(self, y):
        n = y.n
        if n not in self.ymm:
            self.ymm[n] = BitVec("init_ymm%d" % n, 256)
        return self.ymm[n]

    def yset(self, y, v):
        if isinstance(y, X):           # VEX.128 write zeroes 255:128
            v = ZeroExt(128, Extract(127, 0, v))
        self.ymm[y.n] = simplify(v)

    def val(self, op, size=64):
        if isinstance(op, str):
            v = self.get(op)
            return Extract(size - 1, 0, v) if size < 64 else v
        if isinstance(op, R):
            return Extract(op.bits - 1, 0, self.get(op.r))
        if isinstance(op, M):
            return self.load(op, size // 8)
        if isinstance(op, Imm):
            if not op.fits32():
                raise ValueError("imm does not fit int32: %r" % op)
            return self._simm(op, size)
        if isinstance(op, Y):
            return self.yget(op)
        if isinstance(op, X):
            return Extract(127, 0, self.yget(op))
        raise TypeError(op)

    def _simm(self, op, size):
        x = op.v & M64
        s = x - (1 << 64) if x >> 63 else x
        s32 = s & 0xffffffff
        s32 = s32 - (1 << 32) if s32 >> 31 else s32            # asmjit encodes the low 32 bits
        return BitVecVal(s32 & ((1 << size) - 1), size)

    def width(self, op):
        if isinstance(op, R):
            return op.bits
        if isinstance(op, M):
            return op.size * 8
        return 64

    def setr(self, dst, v):
        if isinstance(dst, R):
            old = self.get(dst.r)
            if dst.bits == 32:
                self.reg[dst.r] = simplify(ZeroExt(32, v))
            else:
                self.reg[dst.r] = simplify(Concat(Extract(63, dst.bits, old), v))
        elif isinstance(dst, M):
            self.store(dst, v)
        else:
            self.reg[dst] = simplify(v)

    def _ins(self, name):
        self.trace.append((name, self.cite))

    # ------------------------------------------------------------------ integer
    def mov(self, dst, src):
        self._ins("mov")
        if isinstance(src, str) and src in self.ptr and isinstance(dst, M):
            self.mptr[(dst.base, dst.off)] = self.ptr[src]
            return
        w = self.width(dst) if not isinstance(dst, str) else 64
        if isinstance(src, Imm) and isinstance(dst, str) and not src.fits32():
            self.setr(dst, BitVecVal(src.v & M64, 64))           # mov r64, imm64
            return
        if isinstance(src, (str, R)) and isinstance(dst, M):
            w = self.width(src) if isinstance(src, R) else 64
            self.store(dst.sized(w // 8), self.val(src, w))
            return
        self.setr(dst, self.val(src, w))

    def movsx(self, dst, src, bits):
        self._ins("movsx" if bits < 32 else "movsxd")
        v = self.val(src, bits) if not isinstance(src, R) else self.val(src)
        self.setr(dst, SignExt(64 - bits, v))

    def movbe(self, dst, src):
        self._ins("movbe")
        if isinstance(dst, M):
            v = self.val(src)
            self.store(dst.sized(8), join(list(reversed(lanes(v, 8)))))
        else:
            v = self.load(src, 8)
            self.setr(dst, join(list(reversed(lanes(v, 8)))))

    def lea(self, dst, m):
        self._ins("lea")
        self.ptr[dst if isinstance(dst, str) else dst.r] = (m.base, m.off)
        self.reg.pop(dst if isinstance(dst, str) else dst.r, None)

    def _arith(self, a, b, cin, sub, bits):
        if sub:
            # a - b - cin == a + ~b + (1 - cin) (mod 2^bits); borrow (CF) == NOT carry-out of that sum (SDM SUB/SBB)
            wide = ZeroExt(1, a) + ZeroExt(1, ~b) + ZeroExt(bits, ~cin)
            res = Extract(bits - 1, 0, wide)
            self.cf = ~Extract(bits, bits, wide)
        else:
            wide = ZeroExt(1, a) + ZeroExt(1, b) + ZeroExt(bits, cin)
            res = Extract(bits - 1, 0, wide)
            self.cf = Extract(bits, bits, wide)
        self.zf = b2bv(res == 0)
        self.sf = Extract(bits - 1, bits - 1, res)
        return res

    def _bin(self, name, dst, src, f):
        self._ins(name)
        w = self.width(dst) if not isinstance(dst, str) else 64
        a, b = self.val(dst, w), self.val(src, w)
        self.setr(dst, f(a, b, w))

    def add(self, dst, src):
        self._bin("add", dst, src, lambda a, b, w: self._arith(a, b, BitVecVal(0, 1), False, w))

    def adc(self, dst, src):
        cin = self.cf if self.cf is not None else fresh("cf", 1)
        if "adc->add" in self.faults:
            cin = BitVecVal(0, 1)
        self._bin("adc", dst, src, lambda a, b, w: self._arith(a, b, cin, False, w))

    def sub(self, dst, src):
        self._bin("sub", dst, src, lambda a, b, w: self._arith(a, b, BitVecVal(0, 1), True, w))

    def sbb(self, dst, src):
        cin = self.cf if self.cf is not None else fresh("cf", 1)
        if "drop-borrow" in self.faults:
            cin = BitVecVal(0, 1)
        self._bin("sbb", dst, src, lambda a, b, w: self._arith(a, b, cin, True, w))

    def _logic(self, name, dst, src, f):
        def g(a, b, w):
            r = f(a, b)
            self.cf = BitVecVal(0, 1)
            self.of = BitVecVal(0, 1)
            self.zf = b2bv(r == 0)
            self.sf = Extract(w - 1, w - 1, r)
            return r
        self._bin(name, dst, src, g)

    def and_(self, dst, src):
        self._logic("and", dst, src, lambda a, b: a & b)

    def or_(self, dst, src):
        self._logic("or", dst, src, lambda a, b: a | b)

    def xor_(self, dst, src):
        self._logic("xor", dst, src, lambda a, b: a ^ b)

    def not_(self, dst):
        self._ins("not")
        w = self.width(dst) if not isinstance(dst, str) else 64
        self.setr(dst, ~self.val(dst, w))

    def _undef(self):
        self.cf, self.zf, self.sf, self.of = fresh("ucf", 1), fresh("uzf", 1), fresh("usf", 1), fresh("uof", 1)

    def shl(self, dst, k):
        self._ins("shl")
        c = k.v & 63
        self.setr(dst, self.val(dst) << c)
        self._undef()

    def shr(self, dst, k):
        self._ins("shr")
        c = k.v & 63
        self.setr(dst, LShR(self.val(dst), c))
        self._undef()

    def sar(self, dst, k):
        self._ins("sar")
        c = k.v & 63
        self.setr(dst, self.val(dst) >> c)
        self._undef()

    def shrd(self, dst, src, k):
        self._ins("shrd")
        c = k.v & 63
        d, s = self.val(dst), self.val(src)
        self.setr(dst, d if c == 0 else (LShR(d, c) | (s << (64 - c))))
        self._undef()

    def shld(self, dst, src, k):
        self._ins("shld")
        c = k.v & 63
        d, s = self.val(dst), self.val(src)
        self.setr(dst, d if c == 0 else ((d << c) | LShR(s, 64 - c)))
        self._undef()

    # ------------------------------------------------------------------ AVX (VEX)
    def _src256(self, s):
        if isinstance(s, M):
            return self.load(s, 32)
        return self.yget(s) if isinstance(s, Y) else ZeroExt(128, Extract(127, 0, self.yget(s)))

    def _src(self, s, bits):
        if isinstance(s, M):
            return self.load(s, bits // 8)
        v = self.yget(s)
        return Extract(bits - 1, 0, v)

    def _vbits(self, d):
        return 256 if isinstance(d, Y) else 128

    def _vlogic(self, name, d, a, b, f):
        self._ins(name)
        n = self._vbits(d)
        self.yset(d, ZeroExt(256 - n, f(self._src(a, n), self._src(b, n))) if n < 256 else f(self._src(a, n), self._src(b, n)))

    def vpand(self, d, a, b):
        self._vlogic("vpand", d, a, b, lambda x, y: x & y)

    def vpandn(self, d, a, b):
        self._vlogic("vpandn", d, a, b, lambda x, y: ~x & y)

    def vpor(self, d, a, b):
        self._vlogic("vpor", d, a, b, lambda x, y: x | y)

    def vpxor(self, d, a, b):
        self._vlogic("vpxor", d, a, b, lambda x, y: x ^ y)

    def vpcmpeqd(self, d, a, b):
        self._vlogic("vpcmpeqd", d, a, b, lambda x, y: join(
            [If(p == q, BitVecVal(0xffffffff, 32), BitVecVal(0, 32)) for p, q in zip(lanes(x, 32), lanes(y, 32))]))

    def vpcmpgtq(self, d, a, b):
        self._vlogic("vpcmpgtq", d, a, b, lambda x, y: join(
            [If(p > q, BitVecVal(M64, 64), BitVecVal(0, 64)) for p, q in zip(lanes(x, 64), lanes(y, 64))]))

    def vpermq(self, d, s, imm):
        self._ins("vpermq")
        q = lanes(self._src(s, 256), 64)
        self.yset(d, join([q[(imm >> (2 * i)) & 3] for i in range(4)]))

    def vperm2i128(self, d, a, b, imm):
        self._ins("vperm2i128")
        src = lanes(self._src(a, 256), 128) + lanes(self._src(b, 256), 128)

        def sel(c):
            return BitVecVal(0, 128) if c & 8 else src[c & 3]
        self.yset(d, join([sel(imm & 0xf), sel(imm >> 4)]))

    def vblendps(self, d, a, b, imm):
        self._ins("vblendps")
        x, y = lanes(self._src(a, 256), 32), lanes(self._src(b, 256), 32)
        self.yset(d, join([y[i] if (imm >> i) & 1 else x[i] for i in range(8)]))

    def _vshift(self, name, d, s, imm, w, f):
        self._ins(name)
        n = self._vbits(d)
        ls = lanes(self._src(s, n), w)
        self.yset(d, join([f(v, imm) for v in ls]) if n == 256 else ZeroExt(128, join([f(v, imm) for v in ls])))

    def vpsllq(self, d, s, imm):
        self._vshift("vpsllq", d, s, imm, 64, lambda v, c: BitVecVal(0, 64) if c > 63 else v << c)

    def vpsrlq(self, d, s, imm):
        self._vshift("vpsrlq", d, s, imm, 64, lambda v, c: BitVecVal(0, 64) if c > 63 else LShR(v, c))

    def vpsraw(self, d, s, imm):
        self._vshift("vpsraw", d, s, imm, 16, lambda v, c: v >> min(c, 15))

    def vpshufb(self, d, a, ctrl):
        self._ins("vpshufb")
        n = self._vbits(d)
        src = lanes(self._src(a, n), 8)
        cb = lanes(self._src(ctrl, n), 8)
        out = []
        for j in range(n // 8):
            lane = (j // 16) * 16
            c = cb[j]
            idx = Extract(3, 0, c)
            v = src[lane]
            for k in range(1, 16):
                v = If(idx == k, src[lane + k], v)
            out.append(If(Extract(7, 7, c) == 1, BitVecVal(0, 8), v))
        r = join(out)
        self.yset(d, r if n == 256 else ZeroExt(128, r))

    def vpblendvb(self, d, a, b, mask):
        self._ins("vpblendvb")
        x, y, m = lanes(self._src(a, 256), 8), lanes(self._src(b, 256), 8), lanes(self._src(mask, 256), 8)
        self.yset(d, join([If(Extract(7, 7, m[i]) == 1, y[i], x[i]) for i in range(32)]))

    def vmovaps(self, d, s):
        self._ins("vmovaps")
        self._vmov(d, s)

    def vmovups(self, d, s):
        self._ins("vmovups")
        self._vmov(d, s)

    def _vmov(self, d, s):
        if isinstance(d, M):
            n = self._vbits(s)
            self.store(d.sized(n // 8), self._src(s, n))
        else:
            n = self._vbits(d)
            self.yset(d, ZeroExt(256 - n, self._src(s, n)) if n < 256 else self._src(s, n))

    def vmovd(self, d, s):
        self._ins("vmovd")
        self.yset(d, ZeroExt(224, self._src(s, 32) if isinstance(s, M) else self.val(s, 32)))

    def vmovq(self, d, s):
        self._ins("vmovq")
        if isinstance(d, (str, R)):
            self.setr(d, Extract(63, 0, self.yget(s)))
        else:
            self.yset(d, ZeroExt(192, self._src(s, 64) if isinstance(s, M) else self.val(s, 64)))

    def vpinsrq(self, d, a, r, i):
        self._ins("vpinsrq")
        q = lanes(self._src(a, 128), 64)
        q[i] = self.val(r)
        self.yset(d, ZeroExt(128, join(q)))

    def vinserti128(self, d, a, b, i):
        self._ins("vinserti128")
        l = lanes(self._src(a, 256), 128)
        l[i] = self._src(b, 128)
        self.yset(d, join(l))

    def vzeroupper(self):
        self._ins("vzeroupper")
        for n in list(self.ymm):
            self.ymm[n] = simplify(ZeroExt(128, Extract(127, 0, self.ymm[n])))

    def call(self, target):
        self._ins("call")


def limbs(v):
    return [Extract(64 * i + 63, 64 * i, v) for i in range(4)]


def cat(ls):
    return Concat(ls[3], ls[2], ls[1], ls[0])


# ---------------------------------------------------------------------------------------- branches (added for
# is_bounded_by_bits): a taken jump is recorded as a path condition, execution continues on the fall-through path
def _test(self, a, b):
    self._ins("test")
    w = self.width(a) if not isinstance(a, str) else 64
    r = self.val(a, w) & self.val(b, w)
    self.cf = BitVecVal(0, 1)
    self.of = BitVecVal(0, 1)
    self.zf = b2bv(r == 0)
    self.sf = Extract(w - 1, w - 1, r)


def _vptest(self, a, b):
    self._ins("vptest")
    x, y = self._src(a, 256), self._src(b, 256)
    self.zf = b2bv((x & y) == 0)
    self.cf = b2bv((~x & y) == 0)
    self.sf = BitVecVal(0, 1)
    self.of = BitVecVal(0, 1)


def _jnz(self, label):
    self._ins("jnz")
    self.branches.append((label, self.zf == 0))


def _jmp(self, label):
    self._ins("jmp")
    self.branches.append((label, BoolVal(True)))


def _vmovd_to_gpr(self, d, s):
    self._ins("vmovd")
    self.setr(R(d, 32) if isinstance(d, str) else d, Extract(31, 0, self.yget(s)))


Machine.test = _test
Machine.vptest = _vptest
Machine.jnz = _jnz
Machine.jmp = _jmp
Machine.vmovd_to_gpr = _vmovd_to_gpr
_init = Machine.__init__


def _init2(self, faults=()):
    _init(self, faults)
    self.branches = []


Machine.__init__ = _init2
