"""SqrtPriceMath against exact rational constant-liquidity mathematics.
Q96 sqrt price S = sqrt(P) * 2^96, liquidity L.
 amount0(Sa,Sb) = L * 2^96 * (Sb - Sa) / (Sa * Sb);  amount1(Sa,Sb) = L * (Sb - Sa) / 2^96
 token0 delta a: 1/S' = 1/S +- a/(L 2^96)  -> S' = L 2^96 S / (L 2^96 +- a S)
 token1 delta a: S' = S +- a 2^96 / L
usage: python3 spec_sqrtprice.py [seed]"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdio
from gen import edge_uint, edge_int

SEED = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 45
rng = random.Random(SEED)
Q = 1 << 96
U = 1 << 256
U160 = 1 << 160
MINP, MAXP = 4295128739, 1461446703485210103287273052203988822378723970342


def cdiv(a, b):
    return -((-a) // b)


def rand_price():
    r = rng.random()
    if r < 0.5:
        return max(1, rng.randint(MINP, MAXP) >> rng.randint(0, 120)) if rng.random() < 0.5 else rng.randint(MINP, MAXP)
    if r < 0.7:
        return rng.choice([1, 2, MINP, MINP + 1, MAXP - 1, MAXP, Q, Q - 1, Q + 1, U160 - 1, U160 - 2])
    if r < 0.9:
        return max(1, edge_uint(rng, 160))
    return rng.randint(1, U160 - 1)


def rand_liq():
    r = rng.random()
    if r < 0.1:
        return rng.choice([1, 2, (1 << 128) - 1, 1 << 127, 10 ** 18])
    return max(1, edge_uint(rng, 128))


def rand_amount(S, L, kind):
    return min(U - 1, _rand_amount(S, L, kind))


def _rand_amount(S, L, kind):
    r = rng.random()
    N = L << 96
    if r < 0.3:
        return edge_uint(rng)
    if r < 0.45:
        return edge_uint(rng, 160)
    if r < 0.6 and S:  # token0 boundary: a*S ~ N
        return max(0, N // S + rng.randint(-2, 2))
    if r < 0.7 and S:  # overflow boundary of a*S
        return max(0, (U - 1) // S + rng.randint(-2, 2))
    if r < 0.8:  # token1 boundary: a*2^96/L ~ S
        return max(0, ((S * L) >> 96) + rng.randint(-2, 2))
    if r < 0.9:  # around uint160 max (branch switch)
        return (U160 - 1) + rng.randint(-2, 2)
    return rng.getrandbits(rng.randint(1, 200))


def nextprice():
    R = mdio.Report("SqrtPriceMath.next")
    rows = []
    for _ in range(40000):
        S = rand_price(); L = rand_liq()
        if rng.random() < 0.03: L = 0
        if rng.random() < 0.01: S = 0
        a = rand_amount(S, L, 0)
        if rng.random() < 0.03: a = 0
        rows.append([S, L, a, rng.randint(0, 1)])
    stats = {"next0_add_excess_gt1": 0, "next0_add_maxexcess": 0, "cases_ok": 0}
    # ---- next0
    res = mdio.run("spn0", "sp_next0(uint160,uint128,uint256,bool)", rows, 1)
    for (S, L, a, add), (rv, w, raw) in zip(rows, res):
        tag = f"next0(S={S},L={L},a={a},add={add})"
        if a == 0:
            R.check(not rv and w[0] == S, tag + " a==0 must return S")
            continue
        N = L << 96
        if add:
            den = N + a * S
            if S == 0 or L == 0:
                # degenerate: price 0 or liquidity 0; exact S' = 0. Any non-revert must be 0, revert allowed.
                R.check(rv or w[0] == 0, tag + f" degenerate got {w}")
                continue
            exact_num, exact_den = N * S, den  # S' = N S / den  (< S, fits)
            if rv:
                # only acceptable revert: fallback denominator floor(N/S)+a overflows 2^256
                R.check(N // S + a >= U, tag + f" unexpected revert {raw[:36].hex()}")
                continue
            got = w[0]
            R.check(got * exact_den >= exact_num, tag + f" rounds below exact (price moved too far down) got {got}")
            c = cdiv(exact_num, exact_den)
            ex = got - c
            if ex > 1:
                stats["next0_add_excess_gt1"] += 1
            stats["next0_add_maxexcess"] = max(stats["next0_add_maxexcess"], ex)
            # precise branch taken whenever a*S and N+a*S fit 256 bits: then result must equal ceil exactly
            if a * S < U and N + a * S < U:
                R.check(got == c, tag + f" precise branch must be ceil: exp {c} got {got}")
            else:
                # fallback: ceil(N / (floor(N/S) + a)); must be >= exact and <= S
                R.check(got <= S, tag + " fallback above start price")
        else:
            if S == 0:
                R.check(rv or w[0] == 0, tag + " S=0 remove: degenerate, must revert or return 0"); continue
            if a * S >= N:
                R.check(rv and mdio.sel(raw) == "f5c787f1", tag + f" must revert PriceOverflow, rv={rv} got {w}")
                continue
            c = cdiv(N * S, N - a * S)
            if c >= U:
                R.check(rv, tag + " result >= 2^256 must revert")
            elif c >= U160:
                R.check(rv and mdio.sel(raw) == "93dafdf1", tag + f" result >=2^160 must revert SafeCast, got {rv} {w}")
            else:
                R.check(not rv and w[0] == c, tag + f" exp ceil {c} got {None if rv else w[0]} {raw[:36].hex()}")
    R.note(f"next0 add: cases off from ceil(exact) by >1 unit: {stats['next0_add_excess_gt1']}, max excess {stats['next0_add_maxexcess']} (all in overflow fallback branch, all >= exact)")

    # ---- next1
    res = mdio.run("spn1", "sp_next1(uint160,uint128,uint256,bool)", rows, 1)
    l0_noop = 0
    for (S, L, a, add), (rv, w, raw) in zip(rows, res):
        tag = f"next1(S={S},L={L},a={a},add={add})"
        if L == 0:
            if a == 0 or (not add and a <= U160 - 1):
                # division by zero inside unchecked divRoundingUp -> 0 ; exact math undefined
                if not rv:
                    l0_noop += 1
                continue
            R.check(rv, tag + " L=0 must revert"); continue
        if add:
            c = S + (a * Q) // L  # floor(S + a 2^96 / L)
            if a * Q // L >= U:
                R.check(rv, tag + " quotient overflow must revert"); continue
            if c >= U:
                R.check(rv, tag + " sum >= 2^256 must revert")
            elif c >= U160:
                R.check(rv and mdio.sel(raw) == "93dafdf1", tag + f" must revert SafeCast got {rv} {w}")
            else:
                R.check(not rv and w[0] == c, tag + f" exp floor {c} got {None if rv else w[0]} {raw[:36].hex()}")
        else:
            q = cdiv(a * Q, L)
            if q >= U:
                R.check(rv, tag + " quotient overflow must revert"); continue
            if S <= q:
                R.check(rv and mdio.sel(raw) == "4323a555", tag + f" must revert NotEnoughLiquidity got {rv} {w}")
            else:
                R.check(not rv and w[0] == S - q, tag + f" exp floor {S - q} got {None if rv else w[0]}")
    R.note(f"next1 with L=0 and add=false (or a=0) returns without revert in {l0_noop} cases (division by 0 -> 0); callers guard L!=0")

    # ---- input / output wrappers
    for sig, nm, out in [("sp_nextIn(uint160,uint128,uint256,bool)", "spin", False),
                         ("sp_nextOut(uint160,uint128,uint256,bool)", "spout", True)]:
        res = mdio.run(nm, sig, rows, 1)
        for (S, L, a, z), (rv, w, raw) in zip(rows, res):
            tag = f"{nm}(S={S},L={L},a={a},z={z})"
            if S == 0 or L == 0:
                R.check(rv and mdio.sel(raw) == "4f2461b8", tag + " must revert InvalidPriceOrLiquidity"); continue
            N = L << 96
            if rv:
                # verify revert is mathematically forced
                if not out and z:      # token0 in, price down: never forced except fallback overflow
                    R.check((a * S >= U or N + a * S >= U) and N // S + a >= U, tag + " unexpected revert")
                elif not out and not z:  # token1 in, price up
                    R.check(S + (a * Q) // L >= U160, tag + " unexpected revert")
                elif out and z:        # token1 out, price down
                    R.check(S <= cdiv(a * Q, L), tag + " unexpected revert")
                else:                  # token0 out, price up
                    R.check(a * S >= N or cdiv(N * S, N - a * S) >= U160, tag + " unexpected revert")
                continue
            g = w[0]
            if a == 0:
                R.check(g == S, tag + " a=0"); continue
            if not out and z:   # token0 in: exact S' = NS/(N+aS); must not go below
                R.check(g * (N + a * S) >= N * S and g <= S, tag + f" input0 rounding wrong {g}")
            elif not out:       # token1 in: exact S' = S + a2^96/L; must not exceed
                R.check(g * L <= S * L + a * Q and g >= S, tag + f" input1 rounding wrong {g}")
            elif z:             # token1 out: exact S' = S - a2^96/L; must reach at least (<=)
                R.check(g * L <= S * L - a * Q and g < S, tag + f" output1 rounding wrong {g}")
            else:               # token0 out: exact S' = NS/(N-aS); must reach at least (>=)
                R.check(a * S < N and g * (N - a * S) >= N * S and g > S, tag + f" output0 rounding wrong {g}")
    return R.summary()


def deltas():
    R = mdio.Report("SqrtPriceMath.delta")
    rows = []
    for _ in range(40000):
        Sa = rand_price(); Sb = rand_price()
        if rng.random() < 0.02: Sa = 0
        if rng.random() < 0.05: Sb = Sa
        if rng.random() < 0.1: Sb = min(U160 - 1, Sa + rng.randint(0, 3))
        L = rand_liq() if rng.random() > 0.03 else 0
        rows.append([Sa, Sb, L, rng.randint(0, 1)])
    res0 = mdio.run("spa0", "sp_a0(uint160,uint160,uint128,bool)", rows, 1)
    res1 = mdio.run("spa1", "sp_a1(uint160,uint160,uint128,bool)", rows, 1)
    for (Sa, Sb, L, up), (rv0, w0, raw0), (rv1, w1, raw1) in zip(rows, res0, res1):
        lo, hi = min(Sa, Sb), max(Sa, Sb)
        tag = f"(Sa={Sa},Sb={Sb},L={L},up={up})"
        if lo == 0:
            R.check(rv0 and mdio.sel(raw0) == "00bfc921", "a0" + tag + " must revert InvalidPrice")
        else:
            num, den = L * Q * (hi - lo), lo * hi
            e = cdiv(num, den) if up else num // den
            R.check(not rv0 and w0[0] == e, "a0" + tag + f" exp {e} got {None if rv0 else w0[0]}")
        num = L * (hi - lo)
        e = cdiv(num, Q) if up else num // Q
        R.check(not rv1 and w1[0] == e, "a1" + tag + f" exp {e} got {None if rv1 else w1[0]}")
    # signed variants, absDiff
    rows2 = []
    for (Sa, Sb, L, up) in rows:
        Lc = L >> 1
        l = edge_int(rng, 128) if rng.random() < 0.7 else (Lc if rng.random() < 0.5 else -Lc)
        if rng.random() < 0.02: l = -(1 << 127)
        rows2.append([Sa, Sb, l])
    r0 = mdio.run("spa0s", "sp_a0s(uint160,uint160,int128)", rows2, 1)
    r1 = mdio.run("spa1s", "sp_a1s(uint160,uint160,int128)", rows2, 1)
    for (Sa, Sb, l), (rv0, w0, raw0), (rv1, w1, raw1) in zip(rows2, r0, r1):
        lo, hi = min(Sa, Sb), max(Sa, Sb)
        tag = f"(Sa={Sa},Sb={Sb},l={l})"
        La = abs(l)
        # sign convention: liquidity added (l>=0) -> caller owes -> negative, rounded UP in magnitude;
        # liquidity removed (l<0) -> caller receives -> positive, rounded DOWN
        if lo == 0:
            R.check(rv0, "a0s" + tag + " must revert")
        else:
            num, den = La * Q * (hi - lo), lo * hi
            e = (num // den) if l < 0 else -cdiv(num, den)
            R.check(not rv0 and mdio.s256(w0[0]) == e, "a0s" + tag + f" exp {e} got {None if rv0 else mdio.s256(w0[0])}")
        num = La * (hi - lo)
        e = (num // Q) if l < 0 else -cdiv(num, Q)
        R.check(not rv1 and mdio.s256(w1[0]) == e, "a1s" + tag + f" exp {e} got {None if rv1 else mdio.s256(w1[0])}")
    rows3 = [[rand_price() if rng.random() < 0.8 else edge_uint(rng, 160), rand_price() if rng.random() < 0.8 else edge_uint(rng, 160)] for _ in range(20000)]
    rows3 += [[0, 0], [0, U160 - 1], [U160 - 1, 0], [U160 - 1, U160 - 1]]
    r = mdio.run("spabs", "sp_absDiff(uint160,uint160)", rows3, 1)
    for (a, b), (rv, w, raw) in zip(rows3, r):
        R.check(not rv and w[0] == abs(a - b), f"absDiff({a},{b}) got {w[0]}")
    return R.summary()


if __name__ == "__main__":
    what = [a for a in sys.argv[1:] if not a.isdigit()] or ["nextprice", "deltas"]
    res = [globals()[w]() for w in what]
    json.dump(res, open(os.path.join(mdio.WD, "..", "res_sqrtprice_" + "_".join(what) + ".json"), "w"), indent=1)
    sys.exit(1 if any(r["failures"] for r in res) else 0)
