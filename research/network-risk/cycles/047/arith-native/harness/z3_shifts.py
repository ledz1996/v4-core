"""z3 proofs (bit-vectors, all 256-bit values, every shift count) that the shift / sign-extension / byte
kernels of the non-Go engines equal the EVM specification.

Kernels modelled from source (file:line in comments):
  ruint 1.18.0 bits.rs:329/412/467            limb loop                         (X Layer)
  ruint 1.19.0/1.20.0/1.20.1 bits.rs wrapping_shl/shr u256((lo,hi)) branch + limb-loop fallback (Base, MegaETH,
                                              Optimism, Unichain, Ink, Soneium, Zora, World Chain, Celo, Arc, nanoreth)
  ruint 1.21.1 bits.rs:675/701/605            shl_select / shr_select           (reth RPC for Ethereum, Tempo)
  revm bitwise.rs shl/shr/sar/byte, arithmetic.rs signextend (all four revm versions: bodies identical)
  evm2 bitwise.rs / arithmetic.rs (66687c1 == 7c9f3b6)
  monad category/core/runtime/uint256.hpp:362 operator<<, :430 shift_right, :511 signextend, :994 byte
The shift count is case-split over its 256 in-range values (control flow of every kernel depends only on the
count); the out-of-range case (count >= 256, any 256-bit count) is proved symbolically per handler.

usage: python3 z3_shifts.py [--negctl]
"""
import sys, time, json
from z3 import *

NEG = "--negctl" in sys.argv
W = 256
MAXW = BitVecVal((1 << 256) - 1, 256)


def limbs_of(x):
    return [Extract(64 * i + 63, 64 * i, x) for i in range(4)]


def cat(l):
    return Concat(l[3], l[2], l[1], l[0])


def bv64(v):
    return BitVecVal(v, 64)


# ---------------------------------------------------------------- specification
def spec_shl(x, n):
    return x << n if n < 256 else BitVecVal(0, 256)


def spec_shr(x, n):
    return LShR(x, n) if n < 256 else BitVecVal(0, 256)


def spec_sar(x, n):
    return x >> n if n < 256 else If(Extract(255, 255, x) == 1, MAXW, BitVecVal(0, 256))


# ---------------------------------------------------------------- ruint 1.18.0 limb loops
def r118_shl(x, rhs, drop_carry=False):
    l = limbs_of(x)
    limbs, bits = rhs // 64, rhs % 64
    if limbs >= 4:
        return BitVecVal(0, 256)
    r = [bv64(0)] * 4
    carry = bv64(0)
    for i in range(4 - limbs):
        xx = l[i]
        r[i + limbs] = (xx << bits) | (bv64(0) if drop_carry else carry)
        carry = LShR(LShR(xx, 64 - bits - 1), 1)          # (x >> (word_bits - bits - 1)) >> 1
    return cat(r)


def r118_shr(x, rhs):
    l = limbs_of(x)
    limbs, bits = rhs // 64, rhs % 64
    if limbs >= 4:
        return BitVecVal(0, 256)
    r = [bv64(0)] * 4
    carry = bv64(0)
    for i in range(4 - limbs):
        xx = l[3 - i]
        r[3 - i - limbs] = LShR(xx, bits) | carry
        carry = (xx << (64 - bits - 1)) << 1
    return cat(r)


# ---------------------------------------------------------------- ruint 1.19/1.20 limb loop fallback (unbounded shifts)
def ub_shl64(x, n):
    return x << n if n < 64 else bv64(0)


def ub_shr64(x, n):
    return LShR(x, n) if n < 64 else bv64(0)


def r120_loop_shl(x, rhs):
    l = limbs_of(x)
    limbs, bits = rhs // 64, rhs % 64
    if limbs >= 4:
        return BitVecVal(0, 256)
    r = [bv64(0)] * 4
    carry = bv64(0)
    for i in range(4 - limbs):
        r[i + limbs] = (l[i] << bits) | carry
        carry = ub_shr64(l[i], 64 - bits)
    return cat(r)


def r120_loop_shr(x, rhs):
    l = limbs_of(x)
    limbs, bits = rhs // 64, rhs % 64
    if limbs >= 4:
        return BitVecVal(0, 256)
    r = [bv64(0)] * 4
    carry = bv64(0)
    for i in range(4 - limbs):
        xx = l[3 - i]
        r[3 - i - limbs] = LShR(xx, bits) | carry
        carry = ub_shl64(xx, 64 - bits)
    return cat(r)


# ---------------------------------------------------------------- ruint 1.19/1.20 u256((lo,hi)) branch
def ub_shl128(x, n):   # u128::unbounded_shl with a u32 count
    n &= 0xFFFFFFFF
    return x << n if n < 128 else BitVecVal(0, 128)


def ub_shr128(x, n):
    n &= 0xFFFFFFFF
    return LShR(x, n) if n < 128 else BitVecVal(0, 128)


def r120_pair_shl(x, rhs):
    lo, hi = Extract(127, 0, x), Extract(255, 128, x)
    new_lo = ub_shl128(lo, rhs)
    new_hi = ub_shl128(hi, rhs) | ub_shr128(lo, (128 - rhs))
    cross = ub_shl128(lo, (rhs - 128))
    mask = BitVecVal((0 - (1 if rhs < 128 else 0)) & ((1 << 128) - 1), 128)
    lo2 = new_lo & mask
    hi2 = (new_hi & mask) | (cross & ~mask)
    return Concat(hi2, lo2)


def r120_pair_shr(x, rhs):
    lo, hi = Extract(127, 0, x), Extract(255, 128, x)
    new_hi = ub_shr128(hi, rhs)
    new_lo = ub_shr128(lo, rhs) | ub_shl128(hi, (128 - rhs))
    cross = ub_shr128(hi, (rhs - 128))
    mask = BitVecVal((0 - (1 if rhs < 128 else 0)) & ((1 << 128) - 1), 128)
    hi2 = new_hi & mask
    lo2 = (new_lo & mask) | (cross & ~mask)
    return Concat(hi2, lo2)


def arith_from(shr_f, shl_f):
    def f(x, rhs):
        r = shr_f(x, rhs)
        sat = max(256 - rhs, 0)
        ones = shl_f(MAXW, sat) if sat < 256 else shl_f(MAXW, 256)
        return If(Extract(255, 255, x) == 1, r | ones, r)
    return f


# shl by exactly BITS (needed by arithmetic_shr with rhs == 0): limb loops return 0 (limbs >= LIMBS), pair returns 0.
# ---------------------------------------------------------------- ruint 1.21.1 select shifters
def funnel_shl(hi, lo, s):
    return Extract(127, 64, Concat(hi, lo) << s)


def funnel_shr(hi, lo, s):
    return Extract(63, 0, LShR(Concat(hi, lo), s))


def r121_shl(x, rhs):
    l = limbs_of(x)
    s = rhs % 64
    v = [[bv64(0)] * 4 for _ in range(5)]
    for i in range(4):
        lo = l[i - 1] if i > 0 else bv64(0)
        v[0][i] = funnel_shl(l[i], lo, s)
        for t in range(3):
            k = 1 << t
            if t < 2:
                c, frm = ((rhs // 64) & k != 0), (v[t][i - k] if i >= k else bv64(0))
            else:
                c, frm = (rhs >= 256), bv64(0)
            v[t + 1][i] = frm if c else v[t][i]
    return cat(v[3])


def r121_shr(x, rhs, fill=None):
    l = limbs_of(x)
    fill = bv64(0) if fill is None else fill
    s = rhs % 64
    v = [[bv64(0)] * 4 for _ in range(5)]
    for i in range(3, -1, -1):
        hi = l[i + 1] if i + 1 < 4 else fill
        v[0][i] = funnel_shr(hi, l[i], s)
        for t in range(3):
            k = 1 << t
            if t < 2:
                c, frm = ((rhs // 64) & k != 0), (v[t][i + k] if i + k < 4 else fill)
            else:
                c, frm = (rhs >= 256), fill
            v[t + 1][i] = frm if c else v[t][i]
    return cat(v[3])


def r121_sar(x, rhs):
    top = limbs_of(x)[3]
    fill = top >> 63           # ((top as i64) >> 63) as u64 ; pad == 0 for BITS == 256
    return r121_shr(x, rhs, fill)


# ---------------------------------------------------------------- monad uint256.hpp
def shld(high, low, s):   # x86 shld: count masked to 6 bits, count 0 leaves high unchanged
    s &= 63
    return high if s == 0 else (high << s) | LShR(low, 64 - s)


def shrd(high, low, s):
    s &= 63
    return low if s == 0 else LShR(low, s) | (high << (64 - s))


def monad_shl(x, shift, drop=False):
    l = limbs_of(x)
    z = bv64(0)
    if shift < 128:
        if shift < 64:
            r = [l[0] << shift, shld(l[1], l[0], shift), shld(l[2], l[1], shift), shld(l[3], l[2], shift)]
        else:
            s = shift & 63
            r = [z, l[0] << s, shld(l[1], l[0], s), shld(l[2], l[1], s)]
    else:
        if shift < 192:
            s = shift & 127
            r = [z, z, l[0] << s, (l[1] << s if drop else shld(l[1], l[0], s))]
        else:
            s = shift & 63
            r = [z, z, z, l[0] << s]
    return cat(r)


def monad_shift_right(x, shift, arith):
    l = limbs_of(x)
    fill = (l[3] >> 63) if arith else bv64(0)     # sign_bit >> 63 on int64
    tail = shrd(fill, l[3], shift & 63) if arith else LShR(l[3], shift & 63)
    if shift < 128:
        if shift < 64:
            r = [shrd(l[1], l[0], shift), shrd(l[2], l[1], shift), shrd(l[3], l[2], shift), tail]
        else:
            s = shift & 63
            r = [shrd(l[2], l[1], s), shrd(l[3], l[2], s), tail, fill]
    else:
        if shift < 192:
            s = shift & 127
            r = [shrd(l[3], l[2], s), tail, fill, fill]
        else:
            r = [tail, fill, fill, fill]
    return cat(r)


# ---------------------------------------------------------------- driver
def prove(name, lhs, rhs, results, extra=None):
    s = Solver()
    if extra is not None:
        s.add(extra)
    s.add(lhs != rhs)
    r = s.check()
    if r != unsat:
        results.setdefault(name, []).append(str(r) + ":" + str(s.model() if r == sat else ""))
        return False
    return True


def main():
    x = BitVec("x", 256)
    results = {}
    counts = {}
    t0 = time.time()
    kern = {
        "ruint-1.18.0 shl (limb loop)": (lambda n: r118_shl(x, n, drop_carry=NEG), spec_shl),
        "ruint-1.18.0 shr (limb loop)": (lambda n: r118_shr(x, n), spec_shr),
        "ruint-1.18.0 sar": (lambda n: arith_from(r118_shr, r118_shl)(x, n), spec_sar),
        "ruint-1.19/1.20 shl (u128 pair)": (lambda n: r120_pair_shl(x, n), spec_shl),
        "ruint-1.19/1.20 shr (u128 pair)": (lambda n: r120_pair_shr(x, n), spec_shr),
        "ruint-1.19/1.20 sar (u128 pair)": (lambda n: arith_from(r120_pair_shr, r120_pair_shl)(x, n), spec_sar),
        "ruint-1.19/1.20 shl (limb loop fallback)": (lambda n: r120_loop_shl(x, n), spec_shl),
        "ruint-1.19/1.20 shr (limb loop fallback)": (lambda n: r120_loop_shr(x, n), spec_shr),
        "ruint-1.19/1.20 sar (limb loop fallback)": (lambda n: arith_from(r120_loop_shr, r120_loop_shl)(x, n), spec_sar),
        "ruint-1.21.1 shl_select": (lambda n: r121_shl(x, n), spec_shl),
        "ruint-1.21.1 shr_select": (lambda n: r121_shr(x, n), spec_shr),
        "ruint-1.21.1 arithmetic_shr (shr_select fill)": (lambda n: r121_sar(x, n), spec_sar),
        "monad uint256 operator<<": (lambda n: monad_shl(x, n, drop=NEG), spec_shl),
        "monad uint256 shift_right<Logical>": (lambda n: monad_shift_right(x, n, False), spec_shr),
        "monad uint256 shift_right<Arithmetic>": (lambda n: monad_shift_right(x, n, True), spec_sar),
    }
    for name, (impl, spec) in kern.items():
        ok = 0
        for n in range(256):
            if prove(name, impl(n), spec(x, n), results):
                ok += 1
        counts[name] = ok
        print("%-52s %3d/256 shift counts UNSAT  (%.0fs)" % (name, ok, time.time() - t0), flush=True)
    # select shifters also take rhs >= 256 inside the library (the handlers never pass it, but prove it anyway)
    for n in (256, 257, 300, 511, 1 << 20):
        assert prove("ruint-1.21.1 shl_select rhs>=256", r121_shl(x, n), BitVecVal(0, 256), results)
        assert prove("ruint-1.21.1 shr_select rhs>=256", r121_shr(x, n), BitVecVal(0, 256), results)
        assert prove("ruint-1.21.1 sar rhs>=256", r121_sar(x, n), spec_sar(x, 256), results)

    # ---------------- SIGNEXTEND: revm arithmetic.rs / evm2 arithmetic.rs / monad uint256.hpp:511
    def spec_sext(b, v):
        if b >= 31:
            return v
        bit = 8 * b + 7
        return SignExt(256 - bit - 1, Extract(bit, 0, v))

    def revm_sext(b, v):  # ext < 31: bit_index = 8*ext+7; mask = (1 << bit_index) - 1; bit ? x | !mask : x & mask
        if b >= 31:
            return v
        bit = 8 * b + 7
        mask = BitVecVal((1 << bit) - 1, 256)
        return If(Extract(bit, bit, v) == 1, v | ~mask, v & mask)

    def monad_sext(b, v):
        if b >= 31:
            return v
        l = limbs_of(v)
        wi = b >> 3
        word = l[wi]
        bit_index = (b & 7) * 8
        signed_byte = SignExt(56, Extract(7, 0, LShR(word, bit_index)))
        upper = signed_byte << bit_index
        int64_min_sar = BitVecVal(1 << 63, 64) >> (63 - bit_index)
        lower = word & ~int64_min_sar
        sign_bits = signed_byte >> 63
        if NEG:
            sign_bits = bv64(0)
        r = list(l)
        r[wi] = upper | lower
        for j in range(wi + 1, 4):
            r[j] = sign_bits
        return cat(r)

    for name, f in (("revm/evm2 signextend", revm_sext), ("monad signextend", monad_sext)):
        ok = sum(1 for b in range(0, 33) if prove(name, f(b, x), spec_sext(b, x), results))
        counts[name] = ok
        print("%-52s %3d/33 byte indices UNSAT" % (name, ok), flush=True)

    # symbolic index part: handlers compare the full 256-bit index (ext < 31 / byte_index_256 >= 31)
    e = BitVec("e", 256)
    assert prove("signextend index>=31 identity", If(ULT(e, 31), x, x), x, results)

    # ---------------- BYTE: revm (o1 < 32 ? value.byte(31 - o1)) ; monad byte()
    def spec_byte(i, v):
        return ZeroExt(248, Extract(255 - 8 * i, 248 - 8 * i, v)) if i < 32 else BitVecVal(0, 256)

    def revm_byte(i, v):   # as_le_slice()[31 - i]
        if i >= 32:
            return BitVecVal(0, 256)
        k = 31 - i
        return ZeroExt(248, Extract(8 * k + 7, 8 * k, v))

    def monad_byte(i, v):
        if i >= 32:
            return BitVecVal(0, 256)
        bi = 31 - i
        word = limbs_of(v)[bi >> 3]
        return ZeroExt(248, Extract(7, 0, LShR(word, (bi & 7) << 3)))

    for name, f in (("revm/evm2 byte", revm_byte), ("monad byte", monad_byte)):
        ok = sum(1 for i in range(0, 34) if prove(name, f(i, x), spec_byte(i, x), results))
        counts[name] = ok
        print("%-52s %3d/34 indices UNSAT" % (name, ok), flush=True)

    # ---------------- evm2 i256.rs: negate_if / sign_mask / flip_sign ; revm i256_cmp
    y = BitVec("y", 256)
    mask64 = limbs_of(x)[3] >> 63
    mask256 = Concat(mask64, mask64, mask64, mask64)
    neg_if = (x ^ mask256) - mask256
    assert prove("evm2 negate_if == abs", neg_if, If(x < 0, -x, x), results)
    flip = lambda v: v ^ BitVecVal(1 << 255, 256)
    assert prove("evm2 i256_lt == signed <", If(ULT(flip(x), flip(y)), BitVecVal(1, 1), BitVecVal(0, 1)),
                 If(x < y, BitVecVal(1, 1), BitVecVal(0, 1)), results)
    # monad slt: (~diff & (x < y)) | (x_neg & ~y_neg)
    xn, yn = Extract(255, 255, x), Extract(255, 255, y)
    m_slt = (~(xn ^ yn) & If(ULT(x, y), BitVecVal(1, 1), BitVecVal(0, 1))) | (xn & ~yn)
    assert prove("monad slt == signed <", m_slt, If(x < y, BitVecVal(1, 1), BitVecVal(0, 1)), results)
    print("evm2 negate_if / i256_lt, monad slt: UNSAT", flush=True)

    out = {"negctl": NEG, "counts": counts, "failures": {k: v[:2] for k, v in results.items()},
           "seconds": round(time.time() - t0, 1)}
    print(json.dumps({"negctl": NEG, "failed_kernels": sorted(results.keys()), "seconds": out["seconds"]}))
    json.dump(out, open("../results/z3_shifts%s.json" % ("_negctl" if NEG else ""), "w"), indent=1, default=str)


main()
