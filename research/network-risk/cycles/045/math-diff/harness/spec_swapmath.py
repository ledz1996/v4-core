"""SwapMath against an exact single-step constant-liquidity model.
Exact (rational) amounts between Sc and Sn:
  token0: L 2^96 |Sn-Sc| / (Sn Sc) ; token1: L |Sn-Sc| / 2^96
Fee rate f/1e6 of the gross input:  fee * (1e6 - f) >= f * amountIn
usage: python3 spec_swapmath.py [seed]"""
import sys, os, json, random
from fractions import Fraction as F
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdio
from gen import edge_uint, edge_int

SEED = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 45
rng = random.Random(SEED)
Q = 1 << 96
U = 1 << 256
U160 = 1 << 160
MINP, MAXP = 4295128739, 1461446703485210103287273052203988822378723970342
FEES = [0, 1, 100, 500, 3000, 10000, 100000, 500000, 999999, 1000000]


def ex0(a, b, L):
    lo, hi = min(a, b), max(a, b)
    return F(L * Q * (hi - lo), lo * hi)


def ex1(a, b, L):
    return F(L * abs(b - a), Q)


def rprice():
    r = rng.random()
    if r < 0.6:
        return rng.randint(MINP, MAXP)
    if r < 0.8:
        return max(MINP, min(MAXP, rng.randint(MINP, MAXP) >> rng.randint(0, 120)))
    if r < 0.9:
        return rng.choice([MINP, MINP + 1, MAXP - 1, MAXP, Q, Q + 1, Q - 1])
    return rng.randint(1, U160 - 1)


def rliq():
    r = rng.random()
    if r < 0.05: return 0
    if r < 0.15: return rng.choice([1, 2, (1 << 128) - 1, 10 ** 18, 1 << 127])
    return edge_uint(rng, 128)


def ramount(Sc, St, L, exin):
    # amounts around the amount needed to reach the target, plus edges
    need_in = ex0(Sc, St, L) if Sc >= St else ex1(Sc, St, L)
    need_out = ex1(Sc, St, L) if Sc >= St else (ex0(Sc, St, L) if min(Sc, St) > 0 else F(0))
    r = rng.random()
    if r < 0.15: v = rng.choice([0, 1, 2, 3, (1 << 255) - 1, (1 << 255), 10 ** 18])
    elif r < 0.5:
        base = need_in if exin else need_out
        v = int(base) + rng.randint(-5, 5)
        if exin and rng.random() < 0.5:  # include fee gross-up
            v = int(base * 2) + rng.randint(-5, 5)
    elif r < 0.75: v = rng.getrandbits(rng.randint(1, 255))
    else: v = edge_uint(rng, 255)
    v = max(0, min(v, (1 << 255) - (0 if exin else 1)))
    return -v if exin else v


def step():
    R = mdio.Report("SwapMath.computeSwapStep")
    rows = []
    for _ in range(50000):
        Sc = rprice(); St = rprice()
        if rng.random() < 0.05: St = Sc
        if rng.random() < 0.1: St = max(1, min(U160 - 1, Sc + rng.randint(-3, 3)))
        L = rliq()
        exin = rng.random() < 0.5
        f = rng.choice(FEES) if rng.random() < 0.8 else rng.randint(0, 1000000)
        rem = ramount(Sc, St, L, exin)
        if not exin and f == 1000000 and rng.random() < 0.7:
            f = 999999
        rows.append([Sc, St, L, rem, f])
    # deterministic grid: fees 0,1,typical,999999,1e6 x amounts 0,1,huge x both directions x exact in/out
    for Sc in [Q, MINP + 1, MAXP - 1, 2 ** 120]:
        for St in [MINP, MAXP, Sc, Sc + 1, Sc - 1, Sc // 2 + 1, min(MAXP, Sc * 2)]:
            for L in [0, 1, 10 ** 18, (1 << 128) - 1]:
                for rem in [0, 1, 2, 10 ** 18, (1 << 255) - 1, -1, -2, -(10 ** 18), -(1 << 255)]:
                    for f in FEES:
                        rows.append([Sc, St, L, rem, f])
    res = mdio.run("swstep", "sw_step(uint160,uint160,uint128,int256,uint24)", rows, 4)
    cnt = {"reached": 0, "notreached": 0, "exin": 0, "exout": 0, "fee1e6_exout_revert": 0}
    for (Sc, St, L, rem, f), (rv, w, raw) in zip(rows, res):
        tag = f"step(Sc={Sc},St={St},L={L},rem={rem},f={f})"
        exin = rem < 0
        z = Sc >= St
        if not exin and f == 1000000:
            # NatSpec/Pool: exact-out with 100% fee is not allowed; any outcome other than revert would
            # charge a division by zero -> must revert
            R.check(rv, tag + " exact-out at 100% fee must revert")
            cnt["fee1e6_exout_revert"] += 1
            continue
        if rv:
            R.check(False, tag + f" unexpected revert {raw[:36].hex()}")
            continue
        Sn, ain, aout, fee = w
        cnt["exin" if exin else "exout"] += 1
        # price ends between current and target
        R.check(min(Sc, St) <= Sn <= max(Sc, St), tag + f" price {Sn} outside [current,target]")
        # exact amounts for the realised move Sc -> Sn
        if Sn == Sc:
            need_in = F(0); can_out = F(0)
        else:
            need_in = ex0(Sc, Sn, L) if z else ex1(Sc, Sn, L)
            can_out = ex1(Sc, Sn, L) if z else ex0(Sc, Sn, L)
        R.check(ain >= need_in, tag + f" amountIn {ain} < exact {float(need_in)} (pool under-charged)")
        R.check(aout <= can_out, tag + f" amountOut {aout} > exact {float(can_out)} (pool over-pays)")
        # tightness: no more than 1 unit of rounding
        if exin:  # amountOut is floor of the exact output for the realised move
            R.check(aout == can_out.numerator // can_out.denominator, tag + f" amountOut {aout} != floor(exact {float(can_out)})")
        # fee at least the stated rate of gross input
        R.check(fee * (1000000 - f) >= f * ain, tag + f" fee {fee} below rate on amountIn {ain}")
        if exin:
            A = -rem
            R.check(ain + fee <= A, tag + f" amountIn+fee {ain + fee} > specified {A}")
            if Sn == St:
                cnt["reached"] += 1
                need_full = ex0(Sc, St, L) if z else ex1(Sc, St, L)
                R.check(ain == -((-need_full.numerator) // need_full.denominator), tag + " reached: amountIn != ceil(exact)")
                # remaining less fee must indeed cover it
                R.check(A * (1000000 - f) // 1000000 >= ain, tag + " reached target without enough input")
            else:
                cnt["notreached"] += 1
                # all of the specified amount is consumed
                R.check(ain + fee == A, tag + f" not reached but amountIn+fee {ain + fee} != {A}")
                R.check(ain == A * (1000000 - f) // 1000000, tag + " amountIn != floor(A (1-f))")
                # and that input could not reach the target exactly
                need_full = ex0(Sc, St, L) if z else ex1(Sc, St, L)
                R.check(-((-need_full.numerator) // need_full.denominator) > ain, tag + " stopped short although input sufficed")
        else:
            O = rem
            R.check(aout <= O, tag + f" amountOut {aout} > specified {O}")
            R.check(fee == -((-(ain * f)) // (1000000 - f)), tag + " fee != ceil(in f/(1e6-f))")
            if Sn == St:
                cnt["reached"] += 1
                full_out = ex1(Sc, St, L) if z else ex0(Sc, St, L)
                fo = full_out.numerator // full_out.denominator
                # either the target branch (out = floor(full)) or the remaining-output branch whose rounded-up
                # price landed exactly on the target (out = specified < floor(full))
                R.check(aout == fo or (aout == O and O < fo), tag + f" reached: amountOut {aout} != floor(exact) {fo}")
            else:
                cnt["notreached"] += 1
                R.check(aout == O, tag + f" not reached but amountOut {aout} != specified {O}")
            # amountIn is the ceil of the exact input for the realised move
            R.check(ain == -((-need_in.numerator) // need_in.denominator), tag + f" amountIn {ain} != ceil(exact)")
    R.note(f"computeSwapStep coverage: {cnt}")
    return R.summary()


def target():
    R = mdio.Report("SwapMath.getSqrtPriceTarget")
    rows = []
    for _ in range(30000):
        a = edge_uint(rng, 160); b = edge_uint(rng, 160) if rng.random() < 0.8 else a
        rows.append([rng.randint(0, 1), a, b])
    res = mdio.run("swtgt", "sw_target(bool,uint160,uint160)", rows, 1)
    for (z, n, l), (rv, w, raw) in zip(rows, res):
        e = max(n, l) if z else min(n, l)
        R.check(not rv and w[0] == e, f"target(z={z},next={n},limit={l}) exp {e} got {w[0]}")
    return R.summary()


if __name__ == "__main__":
    what = [a for a in sys.argv[1:] if not a.isdigit()] or ["step", "target"]
    res = [globals()[w]() for w in what]
    json.dump(res, open(os.path.join(mdio.WD, "..", "res_swapmath_" + "_".join(what) + ".json"), "w"), indent=1)
    sys.exit(1 if any(r["failures"] for r in res) else 0)
