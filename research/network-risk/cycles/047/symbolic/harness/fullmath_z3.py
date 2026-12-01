#!/usr/bin/env python3
"""FullMath.mulDiv / mulDivRoundingUp: bit-vector model of src/libraries/FullMath.sol (this checkout),
checked against floor/ceil(a*b/d) computed in double width.

Part A: whole algorithm at reduced word widths W in {8,16,32,64} (constants scaled: not(0)=2^W-1,
        Newton steps = log2(W/4) because the seed is correct to 4 bits).
Part B: full-width (W=256) lemmas for each step.
Each query has a negative control (a planted fault) that must come back SAT.

usage: python3 -I fullmath_z3.py [widths...]   (default 8 16 32 64)
"""
import sys, time, json, random
from z3 import *

RES = []

def rec(name, res, secs, expect):
    ok = (str(res) == expect)
    RES.append(dict(query=name, result=str(res), expected=expect, ok=ok, seconds=round(secs, 2)))
    print(f"{name:70s} {str(res):8s} expect {expect:6s} {'OK' if ok else '<<< MISMATCH'} {secs:.1f}s", flush=True)

def solve(name, constraints, expect, timeout_ms=900_000):
    s = SolverFor("QF_BV")
    s.set("timeout", timeout_ms)
    s.add(*constraints)
    t = time.time()
    r = s.check()
    rec(name, r, time.time() - t, expect)
    if r == sat:
        m = s.model()
        return m
    return None

def b(c):  # bool -> 1/0 word
    return lambda W: If(c, BitVecVal(1, W), BitVecVal(0, W))

def mulmod(a, b, n, W):
    # EVM MULMOD: (a*b) % n in arbitrary precision; n==0 -> 0
    A = ZeroExt(W, a); B = ZeroExt(W, b); N = ZeroExt(W, n)
    return If(n == 0, BitVecVal(0, W), Extract(W - 1, 0, URem(A * B, N)))

def mulDiv_model(a, b, d, W, steps, fault=None):
    """Returns (reverts, result). Transcribed statement by statement from FullMath.sol:14-101."""
    one = BitVecVal(1, W); zero = BitVecVal(0, W)
    NOT0 = BitVecVal(2**W - 1, W)
    prod0 = a * b                                             # line 21
    mm = mulmod(a, b, NOT0, W)                                # line 24
    if fault == "drop_borrow_hi":
        prod1 = mm - prod0
    else:
        prod1 = mm - prod0 - If(ULT(mm, prod0), one, zero)    # line 25
    reverts = Not(UGT(d, prod1))                              # line 30
    small = (prod1 == 0)                                      # line 33
    res_small = UDiv(prod0, d) if fault != "small_div_ceil" else UDiv(prod0 + d - 1, d)  # line 35
    remainder = mulmod(a, b, d, W)                            # line 48
    if fault == "drop_borrow_rem":
        p1 = prod1
    else:
        p1 = prod1 - If(UGT(remainder, prod0), one, zero)     # line 52
    p0 = prod0 - remainder                                    # line 53
    twos = (zero - d) & d                                     # line 59
    dd = UDiv(d, twos)                                        # line 62
    p0 = UDiv(p0, twos)                                       # line 67
    tw = UDiv(zero - twos, twos) + one                        # line 73
    if fault == "flip_no_plus1":
        tw = UDiv(zero - twos, twos)
    p0 = p0 | (p1 * tw)                                       # line 75
    inv = (BitVecVal(3, W) * dd) ^ BitVecVal(2, W)            # line 82
    if fault == "seed_xor3":
        inv = (BitVecVal(3, W) * dd) ^ BitVecVal(3, W)
    n = steps - 1 if fault == "one_newton_step_less" else steps
    for _ in range(n):                                        # lines 86-91
        inv = inv * (BitVecVal(2, W) - dd * inv)
    res_big = p0 * inv                                        # line 99
    return reverts, If(small, res_small, res_big)

def mulDivUp_model(a, b, d, W, steps, fault=None):
    rv, r = mulDiv_model(a, b, d, W, steps, None if fault in ("up_no_increment", "up_no_wrapcheck") else fault)
    rm = mulmod(a, b, d, W)
    nz = (rm != 0)
    if fault == "up_no_increment":
        r2 = r
    else:
        r2 = If(nz, r + 1, r)                                  # line 113 (++result)
    wrap = And(nz, r2 == 0)                                    # require(++result > 0)
    if fault == "up_no_wrapcheck":
        wrap = BoolVal(False)
    return Or(rv, wrap), r2

def spec(a, b, d, W):
    A = ZeroExt(W, a); B = ZeroExt(W, b); D = ZeroExt(W, d)
    P = A * B                                                 # exact: 2W bits hold (2^W-1)^2
    q = UDiv(P, D); rr = URem(P, D)
    qc = q + If(rr != 0, BitVecVal(1, 2 * W), BitVecVal(0, 2 * W))
    LIM = BitVecVal(2**W, 2 * W)
    rev_f = Or(d == 0, UGE(q, LIM))
    rev_c = Or(d == 0, UGE(qc, LIM))
    return rev_f, Extract(W - 1, 0, q), rev_c, Extract(W - 1, 0, qc)

def partA(W):
    steps = {8: 1, 16: 2, 32: 3, 64: 4, 128: 5, 256: 6}[W]
    a, b_, d = BitVecs("a b d", W)
    rf, qf, rc, qc = spec(a, b_, d, W)
    tag = f"W={W} steps={steps}"
    # mulDiv: reverts exactly when spec reverts, else equals floor
    rv, r = mulDiv_model(a, b_, d, W, steps)
    solve(f"A {tag} mulDiv == floor, revert iff d==0|q>=2^W", [Or(rv != rf, And(Not(rv), r != qf))], "unsat")
    rv, r = mulDivUp_model(a, b_, d, W, steps)
    solve(f"A {tag} mulDivRoundingUp == ceil, revert iff ...", [Or(rv != rc, And(Not(rv), r != qc))], "unsat")
    # negative controls
    for f in ["one_newton_step_less", "drop_borrow_rem", "drop_borrow_hi", "flip_no_plus1", "seed_xor3", "small_div_ceil"]:
        rv, r = mulDiv_model(a, b_, d, W, steps, f)
        m = solve(f"A {tag} NEG[{f}] mulDiv", [Or(rv != rf, And(Not(rv), r != qf))], "sat")
        if m is not None:
            RES[-1]["cex"] = {k: m.eval(v, model_completion=True).as_long() for k, v in (("a", a), ("b", b_), ("d", d))}
    for f in ["up_no_increment", "up_no_wrapcheck"]:
        rv, r = mulDivUp_model(a, b_, d, W, steps, f)
        m = solve(f"A {tag} NEG[{f}] mulDivRoundingUp", [Or(rv != rc, And(Not(rv), r != qc))], "sat")
        if m is not None:
            RES[-1]["cex"] = {k: m.eval(v, model_completion=True).as_long() for k, v in (("a", a), ("b", b_), ("d", d))}

def partB(W=256):
    M = 2**W
    one = BitVecVal(1, W); zero = BitVecVal(0, W)
    # B1: high-word reconstruction from mm = P mod (2^W-1). P = a*b <= (2^W-1)^2. Free P, q with
    #     P = q*(2^W-1) + mm, mm < 2^W-1 (definition of EVM MULMOD result with modulus 2^W-1).
    P = BitVec("P", 2 * W); q = BitVec("q", 2 * W); mm = BitVec("mm", W)
    MAXP = BitVecVal((M - 1) ** 2, 2 * W)
    lo = Extract(W - 1, 0, P); hi_true = Extract(2 * W - 1, W, P)
    defn = [ULE(P, MAXP), ULE(q, BitVecVal(M, 2 * W)), ULT(mm, BitVecVal(M - 1, W)),
            P == (q << W) - q + ZeroExt(W, mm)]
    hi = mm - lo - If(ULT(mm, lo), one, zero)
    solve("B1 W=256 prod1 == floor(a*b/2^256) from mulmod(a,b,not(0))", defn + [hi != hi_true], "unsat")
    solve("B1 W=256 NEG[drop lt-borrow]", defn + [mm - lo != hi_true], "sat")
    # B2: remainder subtraction. [hi lo] - r with r <= P gives [hi - (r>lo), lo - r]
    hi_, lo_, r = BitVecs("hi lo r", W)
    X = Concat(hi_, lo_)
    pre = [ULE(ZeroExt(W, r), X)]
    got = Concat(hi_ - If(UGT(r, lo_), one, zero), lo_ - r)
    solve("B2 W=256 [prod1 prod0] - remainder", pre + [got != X - ZeroExt(W, r)], "unsat")
    solve("B2 W=256 NEG[gt->ge borrow]", pre + [Concat(hi_ - If(UGE(r, lo_), one, zero), lo_ - r) != X - ZeroExt(W, r)], "sat")
    # B3: twos = (-d)&d is the largest power of two dividing d (d != 0): power of two, divides d, d/twos odd
    d = BitVec("d", W); k = BitVec("k", W)
    twos = (zero - d) & d
    solve("B3a W=256 twos power of two & lowest set bit of d",
          [d != 0, Not(And(twos != 0, (twos & (twos - 1)) == 0, (d & (twos - 1)) == 0, (d & twos) == twos))], "unsat")
    tw2 = (zero - d) | d
    solve("B3a NEG[twos=(-d)|d]", [d != 0, Not(And(tw2 != 0, (tw2 & (tw2 - 1)) == 0, (d & (tw2 - 1)) == 0, (d & tw2) == tw2))], "sat")
    # B3b: d/twos is odd (exercises the 256-bit UDIV used by the code)
    solve("B3b W=256 denominator/twos odd", [d != 0, Extract(0, 0, UDiv(d, twos)) != 1], "unsat")
    solve("B3b NEG[twos=1 instead]", [d != 0, Extract(0, 0, UDiv(d, one)) != 1], "sat")
    # B3c: flip = (0-twos)/twos + 1 == 2^W/twos mod 2^W, i.e. 1 << (W-k) for twos = 1<<k
    kk = BitVec("kk", W)
    tw = one << kk
    flip = UDiv(zero - tw, tw) + one
    solve("B3c W=256 flip == 2^256/twos (mod 2^256)", [ULT(kk, BitVecVal(W, W)), flip != (one << (BitVecVal(W, W) - kk))], "unsat")
    solve("B3c NEG[no +1]", [ULT(kk, BitVecVal(W, W)), UDiv(zero - tw, tw) != (one << (BitVecVal(W, W) - kk))], "sat")
    # B3d is proved by partB3d_enum (case split on k): the symbolic-k form of the same query ran >25 min
    # without an answer in this cycle and was dropped.
    # B3e: high word of [hi lo]/twos is hi/twos; it is 0 when the quotient (P-r)/d < 2^W ... recorded in RESULT.md (hand step)

def partB_newton():
    # B4: Newton/Hensel. Base: seed (3d)^2 correct to 4 bits for every odd d (low 4 bits of d*x depend only
    # on low 4 bits of d and x; 3d mod 16 depends only on d mod 16; ^2 touches bit 1 only).
    base = all((d0 * (((3 * d0) % 16) ^ 2)) % 16 == 1 for d0 in range(1, 16, 2))
    rec("B4a seed (3d)^2: d*x == 1 mod 16 for all 8 odd residues", "unsat" if base else "sat", 0, "unsat")
    baseneg = all((d0 * (((3 * d0) % 16) ^ 3)) % 16 == 1 for d0 in range(1, 16, 2))
    rec("B4a NEG[seed (3d)^3]", "unsat" if baseneg else "sat", 0, "sat")
    # Hensel step as an integer identity: d*x = 1 + e*p  ==>  d*(x*(2-d*x)) = 1 - e^2 p^2
    d, x, e, p = Ints("d x e p")
    s = Solver(); s.set("timeout", 600000)
    s.add(d * x == 1 + e * p, d * (x * (2 - d * x)) != 1 - e * e * p * p)
    t = time.time(); r = s.check(); rec("B4b Hensel step: d*x=1+e*p => d*x' = 1-(e p)^2 (Int, all values)", r, time.time() - t, "unsat")
    s = Solver(); s.set("timeout", 600000)
    s.add(d * x == 1 + e * p, d * (x * (3 - d * x)) != 1 - e * e * p * p)
    t = time.time(); r = s.check(); rec("B4b NEG[x*(3-d*x)]", r, time.time() - t, "sat")
    # bits after n steps: 4*2^n; 6 steps -> 256 >= 256; 5 steps -> 128 < 256
    rec("B4c 4*2^6 >= 256 (six steps suffice)", "unsat" if 4 * 2**6 >= 256 else "sat", 0, "unsat")
    # concrete check of the code's iterate at W=256 (and NEG with 5 steps)
    rnd = random.Random(47)
    M = 2**256
    def inv_steps(dd, n):
        inv = ((3 * dd) % M) ^ 2
        for _ in range(n):
            inv = (inv * ((2 - dd * inv) % M)) % M
        return inv
    ds = [1, 3, M - 1, M - 3, 2**255 + 1, 2**128 + 1, 2**128 - 1] + [rnd.getrandbits(256) | 1 for _ in range(200000)]
    bad6 = sum(1 for dd in ds if (dd * inv_steps(dd, 6)) % M != 1)
    bad5 = sum(1 for dd in ds if (dd * inv_steps(dd, 5)) % M != 1)
    rec(f"B4d W=256 concrete: 6 steps invert {len(ds)} odd d (bad={bad6})", "unsat" if bad6 == 0 else "sat", 0, "unsat")
    rec(f"B4d NEG[5 steps] bad={bad5}", "sat" if bad5 > 0 else "unsat", 0, "sat")
    # B5: exact division by multiplying with inverse: X = q*dd, dd*inv = 1 + t*M, 0<=q<M  ==> X*inv = q + (q t) M
    X, q, dd, inv, t_ = Ints("X q dd inv t")
    s = Solver(); s.set("timeout", 600000)
    s.add(X == q * dd, dd * inv == 1 + t_ * M, X * inv != q + q * t_ * M)
    t = time.time(); r = s.check(); rec("B5 X=q*dd, dd*inv=1 mod 2^256 => X*inv = q mod 2^256 (Int)", r, time.time() - t, "unsat")
    s = Solver(); s.set("timeout", 600000)
    s.add(X == q * dd + 1, dd * inv == 1 + t_ * M, X * inv != q + q * t_ * M)
    t = time.time(); r = s.check(); rec("B5 NEG[inexact division: X=q*dd+1]", r, time.time() - t, "sat")

def partB3d_enum(W=256, fault=None):
    """B3d by case split on the exponent k of twos = 2^k (k = 0..W-1): for each concrete k the 256-bit UDIVs and
    the MUL by flip have a constant operand. Proves (prod0/twos) | (prod1*flip) == low word of [prod1 prod0] >> k."""
    hi_, lo_ = BitVecs("hi lo", W)
    one = BitVecVal(1, W); zero = BitVecVal(0, W)
    t0 = time.time(); worst = None
    for k in range(W):
        tw = BitVecVal(1 << k, W)
        flip = UDiv(zero - tw, tw) + (one if fault != "flip_no_plus1" else zero)
        got = UDiv(lo_, tw) | (hi_ * flip)
        want = Extract(W - 1, 0, LShR(Concat(hi_, lo_), BitVecVal(k, 2 * W)))
        s = SolverFor("QF_BV"); s.set("timeout", 120000); s.add(got != want)
        r = s.check()
        if r != unsat:
            worst = (k, str(r)); break
    res = "unsat" if worst is None else "sat" if worst[1] == "sat" else "unknown"
    rec(f"B3d W=256 enum k=0..255 prod0/twos|prod1*flip == ([p1 p0]>>k) low {fault or ''}" + (f" first k={worst[0]}" if worst else ""),
        res, time.time() - t0, "sat" if fault else "unsat")

if __name__ == "__main__":
    if "N" in sys.argv[1:]:
        partB_newton(); json.dump(RES, open("fullmath_newton.json", "w"), indent=1); sys.exit(0)
    if "B3d" in sys.argv[1:]:
        partB3d_enum(); partB3d_enum(fault="flip_no_plus1")
        json.dump(RES, open("fullmath_B3d_enum.json", "w"), indent=1); sys.exit(0)
    args = sys.argv[1:]
    widths = [int(w) for w in args if w.isdigit()]
    if "B" in args or not args:
        partB()
    for W in (widths or ([8, 16, 32, 64] if not args else [])):
        partA(W)
    out = "fullmath_results.json"
    for a in args:
        if a.startswith("out="): out = a[4:]
    json.dump(RES, open(out, "w"), indent=1)
    print("ALL OK" if all(r["ok"] for r in RES) else "SOME MISMATCH")
