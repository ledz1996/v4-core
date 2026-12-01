#!/usr/bin/env python3
"""Bit-precise check that the overflow guards in SqrtPriceMath establish exactly the exact-arithmetic facts that
rounding_int.py assumes per branch. Word width W with the 256:160:128:96 ratios scaled (W=32: 20/16/12,
W=64: 40/32/24) and, where z3 finishes, W=256. Negative control: a weakened guard must give SAT."""
import sys, time, json
from z3 import *
RES = []
def run(name, cons, expect, timeout=200000):
    s = SolverFor("QF_BV"); s.set("timeout", timeout); s.add(*cons)
    t = time.time(); r = s.check(); dt = time.time() - t
    e = dict(query=name, result=str(r), expected=expect, ok=str(r) == expect, seconds=round(dt, 2)); RES.append(e)
    print(f"{name:80s} {str(r):8s} expect {expect:6s} {'OK' if e['ok'] else '<<< MISMATCH'} {dt:.1f}s", flush=True)
def guards(W):
    Pb, Lb, R = W * 160 // 256, W * 128 // 256, W * 96 // 256
    S = BitVec("S", W); L = BitVec("L", W); a = BitVec("a", W)
    dom = [ULT(S, BitVecVal(2**Pb, W)), S != 0, ULT(L, BitVecVal(2**Lb, W)), L != 0, a != 0]
    W2 = 2 * W
    eS, eL, ea = ZeroExt(W, S), ZeroExt(W, L), ZeroExt(W, a)
    N1 = L << R                                   # uint256(liquidity) << 96 (never overflows: Lb + R < W)
    eN1 = eL << R
    prod = a * S
    # add, branch 1 (SqrtPriceMath.sol:29-34): taken iff product/amount == S and N1+product >= N1
    g1 = And(UDiv(prod, a) == S, UGE(N1 + prod, N1))
    exact1 = ULT(ea * eS + eN1, BitVecVal(2**W, W2))       # N1 + a*S fits in a word
    run(f"W={W} add-branch1 guard <=> N1 + a*S < 2^W (no wrap)", dom + [g1 != exact1], "unsat")
    run(f"W={W} NEG[guard product >= S]", dom + [And(UGE(prod, S), UGE(N1 + prod, N1)) != exact1], "sat")
    # add, branch 2 (line 39): N1/S + a is checked (0.8): reverts iff it wraps; result fits 160 bits (ceil <= S)
    # remove (lines 42-57): passes iff product/amount == S and N1 > product  <=>  a*S < N1 exactly
    g2 = And(UDiv(prod, a) == S, UGT(N1, prod))
    exact2 = ULT(ea * eS, eN1)
    run(f"W={W} remove guard <=> a*S < N1 exactly", dom + [g2 != exact2], "unsat")
    run(f"W={W} NEG[remove guard without the division test]", dom + [UGT(N1, prod) != exact2], "sat")
    # amount1 (lines 71-82): for a <= 2^Pb-1, a << R does not wrap
    run(f"W={W} amount1: a <= 2^160-1 => (a << 96) exact", dom + [ULE(a, BitVecVal(2**Pb - 1, W)), ZeroExt(W, a << R) != (ea << R)], "unsat")
    run(f"W={W} NEG[bound 2^161-1]", dom + [ULE(a, BitVecVal(2**(Pb + 1) - 1, W)), ZeroExt(W, a << R) != (ea << R)], "sat")
if __name__ == "__main__":
    for W in [int(x) for x in sys.argv[1:] if x.isdigit()] or [32, 64]:
        guards(W)
    json.dump(RES, open("guards_bv.json", "w"), indent=1)
    print("ALL OK" if all(r["ok"] for r in RES) else "SOME MISMATCH")
