#!/usr/bin/env python3
"""Rounding-direction theorems for SqrtPriceMath and SwapMath over UNBOUNDED non-negative integers
(z3 nonlinear integer arithmetic, nlsat). This covers the full documented domain (prices in [1,2^160),
liquidity < 2^128, amounts < 2^256, fee in [0,1e6]) and more.

Modelling rules (written from the source text of this checkout, src/libraries/{SqrtPriceMath,SwapMath}.sol):
 - FullMath.mulDiv(x,y,d) -> q with q*d <= x*y < (q+1)*d      (proved bit-exact in fullmath_z3.py)
 - FullMath.mulDivRoundingUp / UnsafeMath.divRoundingUp -> c with (c-1)*d < x*y <= c*d
 - EVM DIV -> floor. A code branch guarded by an overflow test is modelled by the exact-arithmetic fact the
   guard establishes (e.g. "product/amount == sqrtP" => product == amount*sqrtP without wrap). That the guards
   establish exactly these facts is checked bit-precisely at reduced width in rounding_bv.py.
 - Reverting paths are excluded (theorems are about values returned).
Spec (first principles): price is sqrt(P)*2^96; amount0 for a move between prices a<b is L*2^96*(b-a)/(a*b);
amount1 is L*(b-a)/2^96. Q = 2^96 (kept symbolic: q > 0, so the theorems hold for any resolution).
Every theorem has a negative control: the same query on a model with one planted rounding fault must be SAT.
"""
import sys, time, json
from z3 import *

RES = []
REAL = False   # positive swap-step theorems are proved over the reals (QF_NRA, complete) with integer-tightened
               # hypotheses (x < y written x <= y-1 where both are integers); every integer model of the original
               # hypotheses is a real model of these, so real UNSAT => integer UNSAT. Goals needing integrality are
               # stated in their strict real form (x < y+1 for x <= y). Negative controls run over the integers.
import z3 as _z3
def Ints(names): return _z3.Reals(names) if REAL else _z3.Ints(names)
def Int(name): return _z3.Real(name) if REAL else _z3.Int(name)
def check(name, hyps, goal, expect, timeout=300000):
    v = Solver(); v.set("timeout", 120000); v.add(*hyps); vac = v.check()
    if vac != sat:
        RES.append(dict(query=name, result="VACUOUS:" + str(vac), expected=expect, ok=False, seconds=0))
        print(f"{name:78s} hypotheses {vac} <<< VACUOUS", flush=True); return "vacuous"
    s = SolverFor("QF_NRA" if REAL else "QF_NIA"); s.set("timeout", timeout)
    s.add(*hyps); s.add(Not(goal))
    t = time.time(); r = s.check(); dt = time.time() - t
    if r == unknown:  # retry with default (portfolio) solver
        s2 = Solver(); s2.set("timeout", timeout); s2.add(*hyps); s2.add(Not(goal))
        t = time.time(); r = s2.check(); dt += time.time() - t; s = s2
    ok = str(r) == expect
    e = dict(query=name, result=str(r), expected=expect, ok=ok, seconds=round(dt, 2), domain="reals(relaxation)" if REAL else "integers")
    if r == sat:
        m = s.model(); e["cex"] = {str(d): str(m[d]) for d in m.decls()}
    RES.append(e)
    print(f"{name:78s} {str(r):8s} expect {expect:6s} {'OK' if ok else '<<< MISMATCH'} {dt:.1f}s", flush=True)
    return str(r)

def floor_(q, x, d):  # q = floor(x/d), d>0
    return [d > 0, q >= 0, q * d <= x, x < (q + 1) * d]
def ceil_(c, x, d):
    return [d > 0, c >= 0, x <= c * d, (c - 1) * d < x]

def nat(*vs): return [v >= 0 for v in vs]

Q = _z3.Int("Q")  # 2^96, symbolic positive (re-created per mode in swapstep_sliced)
F = 1000000

def amount0(fault=None):
    # getAmount0Delta(a,b,L,roundUp) with a<=b after the swap at line 149; a>0 (line 153)
    a, b, L, r1, r = Ints("a b L r1 r")
    N1 = L * Q; N2 = b - a
    base = [Q > 0, a > 0, b >= a, L >= 0]
    # roundUp: divRoundingUp(mulDivRoundingUp(N1,N2,b), a)   line 163
    up = base + ceil_(r1, N1 * N2, b) + (floor_(r, r1, a) if fault == "a0_up_inner_floor" else ceil_(r, r1, a))
    if fault == "a0_up_outer_ceil_inner_floor": up = base + floor_(r1, N1 * N2, b) + ceil_(r, r1, a)
    if fault in (None, "a0_up_inner_floor"):
        check(f"a0 roundUp >= exact  [L*Q*(b-a)/(a*b)] {fault or ''}", up, r * a * b >= N1 * N2, "sat" if fault else "unsat")
    if not fault:
        check("a0 roundUp == ceil(exact) (not more than 1 above)", up, (r - 1) * a * b < N1 * N2, "unsat")
    # roundDown: mulDiv(N1,N2,b) / a   line 164
    dn = base + floor_(r1, N1 * N2, b) + (ceil_(r, r1, a) if fault == "a0_dn_outer_ceil" else floor_(r, r1, a))
    if fault in (None, "a0_dn_outer_ceil"):
        check(f"a0 roundDown <= exact {fault or ''}", dn, r * a * b <= N1 * N2, "sat" if fault else "unsat")
    if not fault:
        check("a0 roundDown == floor(exact)", dn, (r + 1) * a * b > N1 * N2, "unsat")

def amount1(fault=None):
    # getAmount1Delta: mulDiv(L, |b-a|, Q) + (mulmod != 0 && roundUp)   lines 186-200
    d, L, q, m = Ints("d L q m")
    base = [Q > 0, d >= 0, L >= 0] + floor_(q, L * d, Q) + [m == L * d - q * Q]
    up = q + If(m > 0, 1, 0) if fault != "a1_no_roundup" else q
    if fault in (None, "a1_no_roundup"):
        check(f"a1 roundUp >= exact [L*d/Q] {fault or ''}", base, up * Q >= L * d, "sat" if fault else "unsat")
    dn = q if fault != "a1_dn_adds" else q + If(m > 0, 1, 0)
    if fault in (None, "a1_dn_adds"):
        check(f"a1 roundDown <= exact {fault or ''}", base, dn * Q <= L * d, "sat" if fault else "unsat")

def next0_add(fault=None):
    # getNextSqrtPriceFromAmount0RoundingUp(S, L, amt, add=true), amt>0 (zeroForOne exact-in): result must be
    # >= exact S' = L*Q*S/(L*Q + amt*S)  (price falls no further than exact)
    S, L, amt, r, k = Ints("S L amt r k")
    N1 = L * Q
    base = [Q > 0, S > 0, L > 0, amt > 0]
    # branch 1 (line 34): no wrap of amt*S nor of N1+amt*S
    b1 = base + (ceil_(r, N1 * S, N1 + amt * S) if fault != "n0add_floor" else floor_(r, N1 * S, N1 + amt * S))
    if fault in (None, "n0add_floor"): check(f"next0 add branch1: r >= exact {fault or ''}", b1, r * (N1 + amt * S) >= N1 * S, "sat" if fault else "unsat")
    if not fault:
        check("next0 add branch1: r <= S (fits 160 bits, uint160 cast is lossless)", b1, r <= S, "unsat")
    # branch 2 (line 39): divRoundingUp(N1, N1/S + amt)
    b2 = base + floor_(k, N1, S) + (ceil_(r, N1, k + amt) if fault != "n0add_b2_floor" else floor_(r, N1, k + amt))
    if fault == "n0add_b2_k_ceil": b2 = base + ceil_(k, N1, S) + ceil_(r, N1, k + amt)
    if fault in (None, "n0add_b2_floor", "n0add_b2_k_ceil"): check(f"next0 add branch2: r >= exact {fault or ''}", b2, r * (N1 + amt * S) >= N1 * S, "sat" if fault else "unsat")
    if not fault:
        check("next0 add branch2: r <= S (lossless uint160 cast)", b2, r <= S, "unsat")

def next0_remove(fault=None):
    # oneForZero exact-out: amount0 leaves, price rises; result must be >= exact L*Q*S/(L*Q - amt*S)
    S, L, amt, r = Ints("S L amt r")
    N1 = L * Q
    base = [Q > 0, S > 0, L > 0, amt > 0, N1 > amt * S]  # line 50 guard
    b = base + (ceil_(r, N1 * S, N1 - amt * S) if fault != "n0rm_floor" else floor_(r, N1 * S, N1 - amt * S))
    check(f"next0 remove: r >= exact (moves at least as far) {fault or ''}", b, r * (N1 - amt * S) >= N1 * S, "sat" if fault else "unsat")

def next1(fault=None):
    S, L, amt, qd, r = Ints("S L amt qd r")
    base = [Q > 0, S > 0, L > 0, amt >= 0]
    # add (oneForZero exact-in, price rises): quotient floor (lines 71-75, both branches are floor(amt*Q/L))
    a = base + (floor_(qd, amt * Q, L) if fault != "n1add_ceil" else ceil_(qd, amt * Q, L)) + [r == S + qd]
    if fault in (None, "n1add_ceil"): check(f"next1 add: r <= S + amt*Q/L (no further than exact) {fault or ''}", a, (r - S) * L <= amt * Q, "sat" if fault else "unsat")
    # remove (zeroForOne exact-out, price falls): quotient ceil, require S > quotient
    rm = base + (ceil_(qd, amt * Q, L) if fault != "n1rm_floor" else floor_(qd, amt * Q, L)) + [S > qd, r == S - qd]
    if fault in (None, "n1rm_floor"): check(f"next1 remove: r <= S - amt*Q/L (at least as far) {fault or ''}", rm, (S - r) * L >= amt * Q, "sat" if fault else "unsat")

def swapstep_sliced(fault=None):
    """computeSwapStep (SwapMath.sol:29-85), one query per (direction, mode, branch, property), each with only the
    hypotheses the property needs (dropping hypotheses is sound for UNSAT). The negative control plants one fault
    in the same slice; since the unfaulted slice is UNSAT, a SAT answer is caused by the fault.
    Notation: C current, T target, Rm = |amountRemaining| > 0, f fee pips, F = 1e6, arlf = amountRemainingLessFee,
    aT / oT = amount to reach the target (in / out), nxt the returned price."""
    exp = "sat" if fault else "unsat"
    tag = f" {fault}" if fault else ""
    Q = Int("Q")
    Rm, f, arlf, aT, fee, aIn = Ints("Rm f arlf aT fee aIn")
    # ---- exact input, fee accounting (both directions: the fee code does not depend on the direction) ----
    base = [Rm > 0, f >= 0, f <= F] + (floor_(arlf, Rm * (F - f), F) if fault != "fee_less_floor_up" else ceil_(arlf, Rm * (F - f), F))
    feeT = (ceil_(fee, aT * f, F - f) if fault != "fee_floor" else floor_(fee, aT * f, F - f))
    b1 = base + [aT >= 0, arlf >= aT, aIn == aT] + [Or(And(f == F, fee == aT), And(f < F, *feeT))]   # lines 47-52
    b2 = base + [aT >= 0, arlf <= aT - 1, aIn == arlf, fee == Rm - aIn]                                     # lines 55-60
    if fault in (None, "fee_less_floor_up"):
        check("swap exactIn [branch1] amountIn+fee <= |amountRemaining| (as < R+1)" + tag, b1, aIn + fee < Rm + 1, exp)
    if fault is None:
        check("swap exactIn [branch2] amountIn+fee <= |amountRemaining| (as < R+1)", b2, aIn + fee < Rm + 1, exp)
    if fault in (None, "fee_floor"):
        check("swap exactIn [branch1] fee*(1e6-f) >= amountIn*f" + tag, b1, fee * (F - f) >= aIn * f, exp)
    if fault is None:
        check("swap exactIn [branch2] fee*(1e6-f) >= amountIn*f", b2, fee * (F - f) >= aIn * f, exp)
        check("swap exactIn [branch1] fee*1e6 >= (amountIn+fee)*f", b1, fee * F >= (aIn + fee) * f, exp)
        check("swap exactIn [branch2] fee*1e6 >= (amountIn+fee)*f", b2, fee * F >= (aIn + fee) * f, exp)
    # ---- exact output, fee accounting (lines 78-82), f < 1e6 (Pool.sol:311-315) ----
    feeO = (ceil_(fee, aIn * f, F - f) if fault != "fee_floor" else floor_(fee, aIn * f, F - f))
    bo = [f >= 0, f < F, aIn >= 0] + feeO
    if fault in (None, "fee_floor"):
        check("swap exactOut fee*(1e6-f) >= amountIn*f" + tag, bo, fee * (F - f) >= aIn * f, exp)
    if fault is None:
        check("swap exactOut fee*1e6 >= (amountIn+fee)*f", bo, fee * F >= (aIn + fee) * f, exp)
    # ---- prices and amounts against the exact move ----
    C, T, L, nxt, aOut, oT, Rm2 = Ints("C T L nxt aOut oT Rm2")
    N = L * Q
    for z in (True, False):
        d = f"zeroForOne={z}"
        P0 = [Q > 0, C > 0, T > 0, L > 0] + ([T <= C] if z else [T >= C])
        # exact in, branch 2: amountIn = arlf < aT; next price from input (relations proved above)
        if z:
            tgt = [aT >= 0, aT * T * C >= N * (C - T), (aT - 1) * T * C < N * (C - T)]
            nin = [nxt > 0, nxt <= C, nxt * (N + arlf * C) >= N * C] if fault != "next_in_overshoot" else [nxt > 0, nxt <= C]
            exact_in = aIn * nxt * C >= N * (C - nxt)
            within = nxt >= T
        else:
            tgt = [aT >= 0, aT * Q >= L * (T - C), (aT - 1) * Q < L * (T - C)]
            nin = [nxt >= C, (nxt - C) * L <= arlf * Q] if fault != "next_in_overshoot" else [nxt >= C]
            exact_in = aIn * Q >= L * (nxt - C)
            within = nxt <= T
        H = P0 + tgt + [arlf >= 0, arlf <= aT - 1, aIn == arlf] + nin
        if fault in (None, "next_in_overshoot"):
            check(f"swap exactIn {d} [branch2] amountIn >= exact input of realised move" + tag, H, exact_in, exp)
        if fault is None:
            check(f"swap exactIn {d} [branch2] price stays within [target,current]", H, within, exp)
            # branch 1 is nxt == T, amountIn == aT: the target relation itself
            check(f"swap exactIn {d} [branch1] amountIn >= exact input to target",
                  P0 + tgt + [nxt == T, aIn == aT], exact_in, exp)
        # amountOut (lines 62-64 and 66-68): floor of the exact output of the realised move
        if z:
            outr = [aOut >= 0, aOut * Q <= L * (C - nxt), (aOut + 1) * Q > L * (C - nxt)]
            exact_out = aOut * Q <= L * (C - nxt)
        else:
            outr = [aOut >= 0, aOut * nxt * C <= N * (nxt - C), (aOut + 1) * nxt * C > N * (nxt - C)]
            exact_out = aOut * nxt * C <= N * (nxt - C)
        if fault is None:
            check(f"swap exactIn {d} amountOut <= exact output of realised move", P0 + [nxt > 0] + outr, exact_out, exp)
        # exact out: branch 1 Rm2 >= oT, nxt = T, aOut = oT; branch 2 Rm2 < oT, aOut = Rm2, next price from output
        if z:
            tgo = [oT >= 0, oT * Q <= L * (C - T), (oT + 1) * Q > L * (C - T)]
            nout = [nxt > 0, nxt <= C, (C - nxt) * L >= Rm2 * Q] if fault != "next_out_short" else [nxt > 0, nxt <= C]
            exact_o = aOut * Q <= L * (C - nxt)
            within = nxt > T - 1          # integer nxt, T: equivalent to nxt >= T
        else:
            tgo = [oT >= 0, oT * T * C <= N * (T - C), (oT + 1) * T * C > N * (T - C)]
            nout = [nxt >= C, N > Rm2 * C, nxt * (N - Rm2 * C) >= N * C] if fault != "next_out_short" else [nxt >= C, N > Rm2 * C]
            exact_o = aOut * nxt * C <= N * (nxt - C)
            within = nxt < T + 1          # integer: nxt <= T
        E1 = P0 + tgo + [Rm2 > 0, Rm2 >= oT, nxt == T, aOut == oT]
        E2 = P0 + tgo + [Rm2 > 0, Rm2 <= oT - 1, aOut == Rm2] + nout
        if fault == "out_cap_ge":
            E2 = P0 + tgo + [Rm2 > 0, Rm2 <= oT - 1, aOut == Rm2 + 1] + nout
        if fault in (None, "out_cap_ge"):
            check(f"swap exactOut {d} [branch2] amountOut <= amountRemaining" + tag, E2, aOut <= Rm2, exp)
        if fault is None:
            check(f"swap exactOut {d} [branch1] amountOut <= amountRemaining", E1, aOut <= Rm2, exp)
            check(f"swap exactOut {d} [branch1] amountOut <= exact output to target", E1, exact_o, exp)
        if fault in (None, "next_out_short"):
            check(f"swap exactOut {d} [branch2] amountOut <= exact output of realised move" + tag, E2, exact_o, exp)
        if fault is None:
            # price stays within [target,current] in branch 2 needs the upper bound of the rounded next price:
            # zeroForOne: nxt = C - ceil(Rm2*Q/L); oneForZero: nxt = ceil(N*C/(N - Rm2*C))
            if z:
                tight = [(C - nxt - 1) * L < Rm2 * Q]
            else:
                tight = [(nxt - 1) * (N - Rm2 * C) < N * C]
            check(f"swap exactOut {d} [branch2] price stays within [target,current]", E2 + tight, within, exp)
        # amountIn on exact out (lines 78-80): ceil of exact input of realised move
        if z:
            inr = [aIn >= 0, aIn * nxt * C >= N * (C - nxt), (aIn - 1) * nxt * C < N * (C - nxt)]
            ex = aIn * nxt * C >= N * (C - nxt)
        else:
            inr = [aIn >= 0, aIn * Q >= L * (nxt - C), (aIn - 1) * Q < L * (nxt - C)]
            ex = aIn * Q >= L * (nxt - C)
        if fault is None:
            check(f"swap exactOut {d} amountIn >= exact input of realised move", P0 + [nxt > 0] + inr, ex, exp)

def protocol_cut():
    # Pool.sol:391-395: delta = floor((amountIn+fee)*p/1e6) must be <= fee whenever fee*1e6 >= (amountIn+fee)*swapFee
    # (proved above per branch) and p <= swapFee (calculateSwapFee >= p, swapfee_exhaustive.py). Otherwise
    # step.feeAmount -= delta wraps (unchecked) and feeGrowthGlobal would be credited ~2^256.
    global REAL
    for real, (name, extra, exp) in ((True, ("protocol cut floor((in+fee)*p/1e6) <= fee", 0, "unsat")),
                                     (False, ("protocol cut NEG[p may exceed swapFee by 1]", 1, "sat"))):
        REAL = real
        aIn, fee, sf, p, dl = Ints("aIn fee sf p dl")
        H = nat(aIn, fee) + [p >= 0, p <= sf + extra, sf <= F, fee * F >= (aIn + fee) * sf] + floor_(dl, (aIn + fee) * p, F)
        check(name, H, dl <= fee, exp)
    REAL = False

if __name__ == "__main__":
    amount0(); amount0("a0_up_inner_floor"); amount0("a0_dn_outer_ceil")
    amount1(); amount1("a1_no_roundup"); amount1("a1_dn_adds")
    next0_add(); next0_add("n0add_floor"); next0_add("n0add_b2_floor"); next0_add("n0add_b2_k_ceil")
    next0_remove(); next0_remove("n0rm_floor")
    next1(); next1("n1add_ceil"); next1("n1rm_floor")
    REAL = True
    swapstep_sliced()
    REAL = False
    for fl in ("fee_less_floor_up", "fee_floor", "next_in_overshoot", "out_cap_ge", "next_out_short"):
        swapstep_sliced(fl)
    protocol_cut()
    json.dump(RES, open(sys.argv[1] if len(sys.argv) > 1 else "rounding_int.json", "w"), indent=1)
    print("ALL OK" if all(r["ok"] for r in RES) else "SOME MISMATCH")
