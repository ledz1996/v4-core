"""z3 transcription of the compile-time literal folds the Monad emitter performs with category/core/runtime/uint256.hpp
(category-labs/monad @ 2690448babbf): operator<<(uint256, uint64) 362, operator<<(uint256, uint256) 413,
shift_right<Logical|Arithmetic> 430 (operator>> 484, sar 539), signextend 511, and the limb-wise &, |, ^, ~,
addc/subb (+, -) 256-288.  shld/shrd are the x86 intrinsics (uint256/intrinsics.hpp:70-88): count in cl, masked to
6 bits by the CPU; every call site passes a count < 64.

Each is proved equal to the EVM definition for every 256-bit input (the shift / byte index symbolic too).
Census inputs (the folds that occur in the PoolManager runtime, from driver.py) are also evaluated concretely.
Negative controls: a planted fault in each transcription must give SAT.

usage: python3 -I z3_folds.py <out.json> [census.json]
"""
import sys, json
from z3 import *

W64 = 64


def limbs(x):
    return [Extract(64 * i + 63, 64 * i, x) for i in range(4)]


def mk(ls):
    return Concat(ls[3], ls[2], ls[1], ls[0])


def shrd(high, low, s8, fault=None):
    c = ZeroExt(56, s8) & 63
    return If(c == 0, low, LShR(low, c) | (high << (64 - c)))


def shld(high, low, s8):
    c = ZeroExt(56, s8) & 63
    return If(c == 0, high, (high << c) | LShR(low, 64 - c))


def u8(v64):
    return Extract(7, 0, v64)


def shl_u64(x, shift0, fault=None):                      # 362
    X = limbs(x)
    s = u8(shift0)
    z = BitVecVal(0, 64)

    def sh(v, k):
        return v << (ZeroExt(56, k) & 63)
    lt64 = mk([sh(X[0], s), shld(X[1], X[0], s), shld(X[2], X[1], s), shld(X[3], X[2], s)])
    s63 = s & 63
    lt128 = mk([z, sh(X[0], s63), shld(X[1], X[0], s63), shld(X[2] if fault != "shl" else X[3], X[1], s63)])
    s127 = s & 127
    lt192 = mk([z, z, sh(X[0], s127), shld(X[1], X[0], s127)])
    ge192 = mk([z, z, z, sh(X[0], s63)])
    r = If(ULT(s, 128), If(ULT(s, 64), lt64, lt128), If(ULT(s, 192), lt192, ge192))
    return If(UGE(shift0, 256), BitVecVal(0, 256), r)


def shl_u256(x, shift, fault=None):                      # 413
    S = limbs(shift)
    return If((S[3] | S[2] | S[1]) != 0, BitVecVal(0, 256), shl_u64(x, S[0], fault))


def shift_right(x, shift0, arith, fault=None):           # 430
    X, S = limbs(x), limbs(shift0)
    if arith:
        top = X[3] if fault != "sar-fill" else X[2]
        fill = (top & BitVecVal(1 << 63, 64)) >> 63           # arithmetic >> 63 of the sign bit
    else:
        fill = BitVecVal(0, 64)
    big = Or((S[3] | S[2] | S[1]) != 0, UGE(S[0], 256))
    s = u8(S[0])
    tail = LShR(X[3], ZeroExt(56, s & 63)) if not arith else shrd(fill, X[3], s & 63)
    if fault == "shr-tail":
        tail = LShR(X[3], ZeroExt(56, s & 31))
    lt64 = mk([shrd(X[1], X[0], s), shrd(X[2], X[1], s), shrd(X[3], X[2], s), tail])
    s63 = s & 63
    lt128 = mk([shrd(X[2], X[1], s63), shrd(X[3], X[2], s63), tail, fill])
    s127 = s & 127
    lt192 = mk([shrd(X[3], X[2], s127), tail, fill, fill])
    ge192 = mk([tail, fill, fill, fill])
    r = If(ULT(s, 128), If(ULT(s, 64), lt64, lt128), If(ULT(s, 192), lt192, ge192))
    return If(big, mk([fill] * 4), r)


def signextend_impl(b, x, fault=None):                   # 511
    X = limbs(x)
    B = limbs(b)
    ge31 = UGE(b, 31)
    byte_index = B[0]
    word_index = LShR(byte_index, 3)
    word = If(word_index == 0, X[0], If(word_index == 1, X[1], If(word_index == 2, X[2], X[3])))
    bit_index = (byte_index & 7) * 8
    sb = Extract(7, 0, LShR(word, bit_index)) if fault != "signextend-int16" else Extract(15, 0, LShR(word, bit_index))
    signed_byte = SignExt(64 - sb.size(), sb)
    upper = signed_byte << bit_index
    int64_min = BitVecVal(1 << 63, 64)
    signed_lower = word & ~(int64_min >> (63 - bit_index))
    sign_bits = signed_byte >> 63
    out = []
    for j in range(4):
        out.append(If(word_index == j, upper | signed_lower, If(UGT(BitVecVal(j, 64), word_index), sign_bits, X[j])))
    return If(ge31, x, mk(out))


def addc(x, y, fault=None):
    X, Y = limbs(x), limbs(y)
    out, c = [], BitVecVal(0, 1)
    for i in range(4):
        s = ZeroExt(1, X[i]) + ZeroExt(1, Y[i]) + ZeroExt(64, c)
        out.append(Extract(63, 0, s))
        c = Extract(64, 64, s) if not (fault == "add-carry" and i == 1) else BitVecVal(0, 1)
    return mk(out)


def subb(x, y):
    X, Y = limbs(x), limbs(y)
    out, b = [], BitVecVal(0, 1)
    for i in range(4):
        d = ZeroExt(1, X[i]) - ZeroExt(1, Y[i]) - ZeroExt(64, b)
        out.append(Extract(63, 0, d))
        b = Extract(64, 64, d)
    return mk(out)


# ---------------------------------------------------------------------------------------------- EVM specs
def spec_shl(shift, x):
    return If(UGE(shift, 256), BitVecVal(0, 256), x << shift)


def spec_shr(shift, x):
    return If(UGE(shift, 256), BitVecVal(0, 256), LShR(x, shift))


def spec_sar(shift, x):
    return If(UGE(shift, 256), x >> 255, x >> shift)


def spec_signextend(b, x):
    bits = []
    res = x
    for k in range(31):
        n = 8 * k + 8
        res = If(b == k, SignExt(256 - n, Extract(n - 1, 0, x)), res)
    return res


def prove(name, impl, spec, extra=()):
    s = Solver()
    s.set("timeout", 600000)
    s.add(*extra)
    s.add(impl != spec)
    r = s.check()
    out = dict(name=name, result=str(r))
    if r == sat:
        m = s.model()
        out["model"] = {str(d): hex(m[d].as_long()) for d in m.decls() if m[d].sort().kind() == Z3_BV_SORT}
    return out


def main():
    x = BitVec("x", 256)
    y = BitVec("y", 256)
    sh = BitVec("shift", 256)
    res = []
    for fault in (None, "neg"):
        f = (lambda n: n) if fault else (lambda n: None)
        tag = "" if fault is None else " [negative control]"
        res.append(prove("operator<<(uint256,uint256) == EVM SHL" + tag, shl_u256(x, sh, f("shl")), spec_shl(sh, x)))
        res.append(prove("operator>> (shift_right Logical) == EVM SHR" + tag, shift_right(x, sh, False, f("shr-tail")), spec_shr(sh, x)))
        res.append(prove("monad::sar == EVM SAR" + tag, shift_right(x, sh, True, f("sar-fill")), spec_sar(sh, x)))
        res.append(prove("monad::signextend == EVM SIGNEXTEND" + tag, signextend_impl(sh, x, f("signextend-int16")), spec_signextend(sh, x)))
        res.append(prove("operator+ (addc chain) == EVM ADD" + tag, addc(x, y, f("add-carry")), x + y))
        if fault is None:
            res.append(prove("operator- (subb chain) == EVM SUB", subb(x, y), x - y))
            X, Y = limbs(x), limbs(y)
            res.append(prove("operator& limb-wise == EVM AND", mk([X[i] & Y[i] for i in range(4)]), x & y))
            res.append(prove("operator| limb-wise == EVM OR", mk([X[i] | Y[i] for i in range(4)]), x | y))
            res.append(prove("operator^ limb-wise == EVM XOR", mk([X[i] ^ Y[i] for i in range(4)]), x ^ y))
            res.append(prove("operator~ limb-wise == EVM NOT", mk([~X[i] for i in range(4)]), ~x))
    # census: concrete evaluation of the folds that occur
    census = []
    if len(sys.argv) > 2:
        d = json.load(open(sys.argv[2]))
        for where, name, args, out in d["folds"]:
            a = [int(v, 16) for v in args]
            A = [BitVecVal(v, 256) for v in a]
            impl = {"AND": lambda: mk([limbs(A[0])[i] & limbs(A[1])[i] for i in range(4)]),
                    "OR": lambda: mk([limbs(A[0])[i] | limbs(A[1])[i] for i in range(4)]),
                    "XOR": lambda: mk([limbs(A[0])[i] ^ limbs(A[1])[i] for i in range(4)]),
                    "ADD": lambda: addc(A[0], A[1]), "SUB": lambda: subb(A[0], A[1]),
                    "SHL": lambda: shl_u256(A[1], A[0]), "SHR": lambda: shift_right(A[1], A[0], False),
                    "SAR": lambda: shift_right(A[1], A[0], True), "SIGNEXTEND": lambda: signextend_impl(A[0], A[1])}.get(name)
            v = simplify(impl()).as_long() if impl else None
            census.append(dict(where=where, op=name, args=args, driver_fold=out, cpp_model=hex(v) if v is not None else None,
                               agree=(v == int(out, 16)) if v is not None else None))
    json.dump(dict(proofs=res, census=census), open(sys.argv[1], "w"), indent=1)
    for r in res:
        print("%-60s %s" % (r["name"], r["result"]))
    for c in census:
        print("census", c)


if __name__ == "__main__":
    main()
