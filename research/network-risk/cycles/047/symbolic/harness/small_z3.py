#!/usr/bin/env python3
"""Part 3: 256-bit bit-vector models of three assembly blocks, checked against first-principles specs.
 - ProtocolFeeLibrary.calculateSwapFee (src/libraries/ProtocolFeeLibrary.sol:39-46)
 - Pool.tickSpacingToMaxLiquidityPerTick (src/libraries/Pool.sol:565-582)
 - TickBitmap.compress (src/libraries/TickBitmap.sol:16-29)
Each with a planted-fault negative control (must be SAT).
"""
import sys, time, json
from z3 import *
RES = []
W = 256
def V(x): return BitVecVal(x, W)
def run(name, cons, expect, timeout=900_000, logic="QF_BV"):
    s = SolverFor(logic); s.set("timeout", timeout); s.add(*cons)
    t = time.time(); r = s.check(); dt = time.time() - t
    e = dict(query=name, result=str(r), expected=expect, ok=str(r) == expect, seconds=round(dt, 2))
    if r == sat:
        m = s.model(); e["cex"] = {str(d): m[d].as_signed_long() if is_bv_value(m[d]) and m[d].size() <= 32 else str(m[d]) for d in m.decls()}
    RES.append(e)
    print(f"{name:75s} {str(r):8s} expect {expect:6s} {'OK' if e['ok'] else '<<< MISMATCH'} {dt:.1f}s", flush=True)

# ---------- calculateSwapFee ----------
# Width reduction (stated, not assumed silently): the inputs are a uint16 and a uint24 masked to 12 and 24 bits,
# so every intermediate of the assembly block (and(...)=<2^12, <2^24; mul <2^36; add <2^25; div <2^36) is below
# 2^37 and EVM 256-bit ADD/MUL/DIV/SUB-without-borrow agree with 64-bit ones on them. The only SUB is
# (p+l) - floor(p*l/1e6), which does not borrow because floor(p*l/1e6) <= l for p <= 4095 (checked below as part
# of the same query family). So the block is modelled exactly at 64 bits.
def swapfee_code(p, l, mask_p=0xfff, div_c=1000000, ceil=False, Wd=64):
    VV = lambda x: BitVecVal(x, Wd)
    s = p & VV(mask_p)
    l = l & VV(0xffffff)
    num = s * l
    d = UDiv(num, VV(div_c)) if not ceil else UDiv(num + VV(div_c - 1), VV(div_c))
    return s + l - d, d, s, l

def swapfee():
    Wd = 64
    p16 = BitVec("p16", 16); l24 = BitVec("l24", 24)
    p = ZeroExt(Wd - 16, p16); l = ZeroExt(Wd - 24, l24)
    E = 1000000; VE = BitVecVal(E, Wd)
    dom = [ULE(p, BitVecVal(1000, Wd)), ULE(l, VE)]
    dom12 = [ULE(p, BitVecVal(4095, Wd)), ULE(l, VE)]
    c, d, s_, l_ = swapfee_code(p, l)
    # spec (first principles, from the NatSpec at ProtocolFeeLibrary.sol:36-37): the protocol takes p of the input,
    # the LP takes l of what remains, rounded up: fee = p + ceil(l*(1e6-p)/1e6). Characterised without division:
    # c*1e6 >= p*1e6 + l*(1e6-p) > (c-1)*1e6.
    X = p * VE + l * (VE - p)
    run("calculateSwapFee no borrow in sub: floor(p*l/1e6) <= l (p<=4095)", dom12 + [UGT(d, l_)], "unsat")
    run("calculateSwapFee == p + ceil(l*(1e6-p)/1e6) (p<=1000, l<=1e6)", dom + [Or(ULT(c * VE, X), Not(ULT((c - 1) * VE, X)))], "unsat")
    run("calculateSwapFee <= 1e6 and >= p (p<=1000)", dom + [Or(UGT(c, VE), ULT(c, p))], "unsat")
    run("calculateSwapFee == p iff l == 0", dom + [(c == p) != (l == 0)], "unsat")
    run("calculateSwapFee <= 1e6 and >= p for any 12-bit p", dom12 + [Or(UGT(c, VE), ULT(c, p))], "unsat")
    cm = swapfee_code(p, l, mask_p=0xff)[0]
    run("NEG[mask 0xff] == spec", dom + [Or(ULT(cm * VE, X), Not(ULT((cm - 1) * VE, X)))], "sat")
    cc = swapfee_code(p, l, ceil=True)[0]
    run("NEG[ceil instead of floor] == spec", dom + [Or(ULT(cc * VE, X), Not(ULT((cc - 1) * VE, X)))], "sat")
    cd = swapfee_code(p, l, div_c=100000)[0]
    run("NEG[divide by 1e5] <= 1e6 & >= p", dom + [Or(UGT(cd, VE), ULT(cd, p))], "sat")

# ---------- tickSpacingToMaxLiquidityPerTick ----------
MIN_TICK, MAX_TICK = -887272, 887272
def mlpt_code(ts24, fault=None):
    ts = SignExt(W - 24, ts24)
    MIN = V(MIN_TICK % 2**W); MAX = V(MAX_TICK)
    corr = If(SRem(MIN, ts) < 0, V(1), V(0))  # slt(smod(MIN_TICK, ts), 0); EVM smod = z3 SRem (sign of dividend)
    if fault == "no_floor_fix": corr = V(0)
    minT = (MIN / ts) - corr               # z3 '/' on BitVec is signed division (truncating) == EVM sdiv
    maxT = MAX / ts
    num = maxT - minT + V(1)
    if fault == "no_plus1": num = maxT - minT
    return num, UDiv((V(1) << 128) - V(1), num)

def mlpt():
    s15 = BitVec("ts", 24)
    dom = [s15 >= 1, s15 <= 32767]
    num, res = mlpt_code(s15)
    tsI = SignExt(64 - 24, s15)   # 64-bit spec arithmetic
    MAXI = BitVecVal(MAX_TICK, 64)
    # spec from the comment: minTick = floor(MIN/ts), maxTick = trunc(MAX/ts), numTicks = maxTick-minTick+1.
    # floor(MIN/ts) = -ceil(MAX/ts) since MIN = -MAX.  ceil(x/t) = (x + t - 1)/t for x,t>0 (unsigned).
    fl = UDiv(MAXI, tsI); ce = UDiv(MAXI + tsI - 1, tsI)
    num_spec = fl + ce + 1
    U = fl + fl + 1     # usable compressed ticks: c with c*ts in [MIN,MAX] -> c in [-floor(MAX/ts), floor(MAX/ts)]
    M128 = BitVecVal(2**128 - 1, 256)
    run("maxLiquidityPerTick numTicks == floor(MAX/ts)+ceil(MAX/ts)+1 (comment formula)", dom + [Extract(63, 0, num) != num_spec, ], "unsat")
    run("maxLiquidityPerTick == (2^128-1)/numTicks, fits uint128", dom + [Or(res != UDiv(M128, ZeroExt(192, num_spec)), UGT(res, M128))], "unsat")
    run("usableTicks * maxLiquidityPerTick <= 2^128-1", dom + [UGT(ZeroExt(192, U) * res, M128)], "unsat")
    run("NEG[no +1] usable*max <= 2^128-1", dom + [UGT(ZeroExt(192, U) * mlpt_code(s15, "no_plus1")[1], M128)], "sat")
    run("NEG[no floor fix] numTicks == comment formula", dom + [Extract(63, 0, mlpt_code(s15, "no_floor_fix")[0]) != num_spec], "sat")

# ---------- compress ----------
def compress_code(t24, s24, fault=None):
    t = SignExt(W - 24, t24); s = SignExt(W - 24, s24)
    lt = If(SRem(t, s) < 0, V(1), V(0))      # slt(smod(tick, ts), 0); EVM smod takes the sign of the dividend
    if fault == "lt_for_slt": lt = If(ULT(SRem(t, s), V(0)), V(1), V(0))   # unsigned lt: never true
    return (t / s) - lt

def compress():
    t = BitVec("tick", 24); s = BitVec("ts", 24)
    dom = [s >= 1, s <= 32767]
    c = compress_code(t, s)
    # spec: q = floor(tick/ts) <=> q*ts <= tick < (q+1)*ts, checked in 64-bit signed arithmetic (no overflow:
    # |q| <= 2^23, ts < 2^15). Also the 256-bit result must be the sign extension of its low 24 bits.
    q = Extract(63, 0, c); T = SignExt(40, t); S = SignExt(40, s)
    bad = Or(c != SignExt(W - 24, Extract(23, 0, c)), Not(q * S <= T), Not(T < (q + 1) * S))
    run("compress == floor(tick/ts) for all int24 tick, ts in [1,32767]", dom + [bad], "unsat")
    c2 = compress_code(t, s, "lt_for_slt"); q2 = Extract(63, 0, c2)
    run("NEG[lt for slt] compress == floor", dom + [Or(Not(q2 * S <= T), Not(T < (q2 + 1) * S))], "sat")

def compress_int():
    """compress over unbounded integers using the EVM definitions of SDIV and SMOD for a positive divisor
    (yellow paper: SDIV = sgn(a)sgn(b)floor(|a|/|b|), SMOD = sgn(a)(|a| mod |b|)); signextend(2, x) is the identity
    on clean int24 inputs. Domain: tick any int24, ts in [1, 32767]. Spec: c*ts <= tick < (c+1)*ts."""
    t, s, q0 = Ints("t s q0")
    at = If(t >= 0, t, -t); sg = If(t >= 0, 1, -1)
    H = [s >= 1, s <= 32767, t >= -2**23, t < 2**23, q0 >= 0, q0 * s <= at, at < (q0 + 1) * s]
    sdiv = sg * q0; smod = sg * (at - q0 * s)
    for fault, exp in ((None, "unsat"), ("lt_for_slt", "sat")):
        corr = If(smod < 0, 1, 0) if fault is None else 0   # unsigned lt(x, 0) is always 0
        c = sdiv - corr
        run(f"compress (EVM SDIV/SMOD semantics, integers) == floor(tick/ts) {fault or ''}",
            H + [Not(And(c * s <= t, t < (c + 1) * s, c >= -2**23, c < 2**23))], exp, logic="QF_NIA")

if __name__ == "__main__":
    which = sys.argv[1:] or ["swapfee", "mlpt", "compress", "compress_int"]
    for w in which:
        if w.endswith(".json"): continue
        globals()[w]()
    out = [a for a in sys.argv[1:] if a.endswith(".json")]
    json.dump(RES, open(out[0] if out else "small_z3.json", "w"), indent=1)
    print("ALL OK" if all(r["ok"] for r in RES) else "SOME MISMATCH")
