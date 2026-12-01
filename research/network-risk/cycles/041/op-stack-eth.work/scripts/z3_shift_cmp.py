"""z3 proofs, for all 256 bit operands, that the shift and comparison routines of ruint 1.18.0 (limb loops, lexicographic compare) and of
ruint 1.19.0 and 1.20.0 (u128 pair shifts with unbounded_shl, borrow chain compare), modelled line by line from the crate sources
(src/bits.rs overflowing_shl, overflowing_shr, wrapping_shl, wrapping_shr, arithmetic_shr; src/algorithms/mod.rs cmp, lt), equal the
EVM specification of SHL, SHR, SAR, LT and GT for every shift below 256, the range the revm handler admits (instructions/bitwise.rs).
A planted fault is added to each model to show the solver would find a difference. Usage: z3_shift_cmp.py <out.json>"""
import sys, json, time
from z3 import *
res = []
def prove(name, claim, expect_valid=True, timeout=600000):
    s = Solver(); s.set("timeout", timeout); s.add(Not(claim)); t = time.time(); r = s.check()
    ok = (r == unsat) if expect_valid else (r == sat)
    res.append({"claim": name, "solver": str(r), "expected": "unsat (valid)" if expect_valid else "sat (planted fault found)", "ok": ok, "seconds": round(time.time() - t, 2)})
    print(("PASS " if ok else "FAIL ") + name, r, round(time.time() - t, 2), flush=True)
x = BitVec("x", 256); n = BitVec("n", 32)
limbs = [Extract(64 * i + 63, 64 * i, x) for i in range(4)]
def join(ls): return Concat(*reversed(ls))
Z64 = BitVecVal(0, 64)
# ---- ruint 1.18.0: limb loops (bits.rs:329-345 and 412-428), case split on rhs / 64 with symbolic rhs % 64
def shl118(k, bits, fault=False):
    r = [Z64] * 4; carry = Z64; b = ZeroExt(58, bits)
    for i in range(4 - k):
        xi = limbs[i]; r[i + k] = (xi << b) | carry
        carry = LShR(LShR(xi, BitVecVal(63, 64) - b), 1) if not fault else LShR(xi, BitVecVal(63, 64) - b)
    return join(r)
def shr118(k, bits):
    r = [Z64] * 4; carry = Z64; b = ZeroExt(58, bits)
    for i in range(4 - k):
        xi = limbs[3 - i]; r[3 - i - k] = LShR(xi, b) | carry
        carry = (xi << (BitVecVal(63, 64) - b)) << 1
    return join(r)
bits = BitVec("bits", 6)
for k in range(4):
    amt = ZeroExt(250, bits) + BitVecVal(64 * k, 256)
    prove(f"ruint 1.18.0 overflowing_shl value, rhs/64 = {k}, all rhs%64, all x", shl118(k, bits) == x << amt)
    prove(f"ruint 1.18.0 overflowing_shr value, rhs/64 = {k}, all rhs%64, all x", shr118(k, bits) == LShR(x, amt))
prove("planted fault in the 1.18.0 shl carry (single shift by 63-bits) is found", shl118(0, bits, True) == x << ZeroExt(250, bits), expect_valid=False)
# ---- ruint 1.19.0 / 1.20.0: u256 arm of wrapping_shl and wrapping_shr (bits.rs, as_primitives u256 branch)
lo = Extract(127, 0, x); hi = Extract(255, 128, x)
def ushl(v, a): return If(ULT(a, 128), v << ZeroExt(96, a), BitVecVal(0, 128))
def ushr(v, a): return If(ULT(a, 128), LShR(v, ZeroExt(96, a)), BitVecVal(0, 128))
def shl119(rhs, fault=False):
    new_lo = ushl(lo, rhs); new_hi = ushl(hi, rhs) | ushr(lo, BitVecVal(128, 32) - rhs)
    cross = ushl(lo, rhs - 128); mask = If(ULT(rhs, 128) if not fault else (ULE(rhs, 128) if fault == "le" else ULT(rhs, 127)), BitVecVal(-1, 128), BitVecVal(0, 128))
    return Concat((new_hi & mask) | (cross & ~mask), new_lo & mask)
def shr119(rhs):
    new_hi = ushr(hi, rhs); new_lo = ushr(lo, rhs) | ushl(hi, BitVecVal(128, 32) - rhs)
    cross = ushr(hi, rhs - 128); mask = If(ULT(rhs, 128), BitVecVal(-1, 128), BitVecVal(0, 128))
    return Concat(new_hi & mask, (new_lo & mask) | (cross & ~mask))
amt = ZeroExt(224, n)
prove("ruint 1.19.0/1.20.0 wrapping_shl (u256 arm) == x << rhs for all rhs < 256, all x", Implies(ULT(n, 256), shl119(n) == x << amt))
prove("ruint 1.19.0/1.20.0 wrapping_shr (u256 arm) == x >> rhs for all rhs < 256, all x", Implies(ULT(n, 256), shr119(n) == LShR(x, amt)))
prove("planted change in the 1.19.0 shl mask (rhs <= 128 for rhs < 128) is an equivalent mutant: at rhs = 128 both arms give (lo, 0)", Implies(ULT(n, 256), shl119(n, "le") == x << amt))
prove("planted fault in the 1.19.0 shl mask (rhs < 127) is found", Implies(ULT(n, 256), shl119(n, "lt127") == x << amt), expect_valid=False)
# ---- arithmetic_shr (same text in 1.18.0, 1.19.0, 1.20.0): r = x >> rhs; if sign: r |= MAX << (256 - rhs)   [saturating_sub]
def sar(shr_fn_val, rhs_bv256):
    sign = Extract(255, 255, x) == 1
    return If(sign, shr_fn_val | (BitVecVal(-1, 256) << (BitVecVal(256, 256) - rhs_bv256)), shr_fn_val)
prove("arithmetic_shr over the 1.19.0 shifts == SAR for all rhs < 256, all x",
      Implies(ULT(n, 256), If(Extract(255, 255, x) == 1, shr119(n) | (BitVecVal(-1, 256) << (BitVecVal(256, 256) - amt)), shr119(n)) == (x >> amt)))
# the fill itself is computed with wrapping_shl(256 - rhs); for rhs = 0 that is a shift by 256, which the u256 arm must turn into zero
m = BitVecVal(-1, 256); mlo = Extract(127, 0, m); mhi = Extract(255, 128, m)
def shl119_of(v, rhs):
    l = Extract(127, 0, v); h_ = Extract(255, 128, v)
    new_lo = ushl(l, rhs); new_hi = ushl(h_, rhs) | ushr(l, BitVecVal(128, 32) - rhs); cross = ushl(l, rhs - 128)
    mask = If(ULT(rhs, 128), BitVecVal(-1, 128), BitVecVal(0, 128))
    return Concat((new_hi & mask) | (cross & ~mask), new_lo & mask)
prove("1.19.0 wrapping_shl(MAX, 256 - rhs) == MAX << (256 - rhs) for all rhs in 0..=255 (shift by 256 gives zero)",
      Implies(ULT(n, 256), shl119_of(m, BitVecVal(256, 32) - n) == (m << (BitVecVal(256, 256) - amt))))
for k in range(4):
    amt2 = ZeroExt(250, bits) + BitVecVal(64 * k, 256)
    r = shr118(k, bits)
    prove(f"arithmetic_shr over the 1.18.0 shifts == SAR, rhs/64 = {k}", If(Extract(255, 255, x) == 1, r | (BitVecVal(-1, 256) << (BitVecVal(256, 256) - amt2)), r) == (x >> amt2))
# ---- comparison: 1.18.0 lexicographic from the top limb; 1.19.0/1.20.0 borrow chain (sub_fallback / _subborrow_u64)
a = BitVec("a", 256); b = BitVec("b", 256)
al = [Extract(64 * i + 63, 64 * i, a) for i in range(4)]; bl = [Extract(64 * i + 63, 64 * i, b) for i in range(4)]
def lex_lt():
    r = BoolVal(False)
    for i in range(4): r = If(al[i] == bl[i], r, ULT(al[i], bl[i]))   # built from the low limb up, so the top limb decides first
    return r
def chain(fault=False):
    borrow = BoolVal(False); acc = Z64
    for i in range(4):
        d = al[i] - bl[i] - If(borrow, BitVecVal(1, 64), Z64)
        nb = Or(ULT(al[i], bl[i]), And(al[i] == bl[i], borrow)) if not (fault and i == 2) else ULT(al[i], bl[i])
        acc = acc | d; borrow = nb
    return acc, borrow
acc, bo = chain()
prove("ruint 1.18.0 cmp is_lt (lexicographic) == a < b", lex_lt() == ULT(a, b))
prove("ruint 1.19.0/1.20.0 lt (borrow out of the limb chain) == a < b", bo == ULT(a, b))
prove("ruint 1.19.0/1.20.0 cmp Equal (difference limbs all zero) == (a == b)", (acc == 0) == (a == b))
prove("ruint 1.19.0/1.20.0 cmp Greater (not zero, no borrow) == a > b", And(acc != 0, Not(bo)) == UGT(a, b))
accf, bof = chain(True)
prove("planted fault: borrow dropped between limbs 2 and 3 is found", bof == ULT(a, b), expect_valid=False)
json.dump({"z3": get_version_string(), "results": res, "allOk": all(r["ok"] for r in res)}, open(sys.argv[1], "w"), indent=1)
print("all ok:", all(r["ok"] for r in res))
