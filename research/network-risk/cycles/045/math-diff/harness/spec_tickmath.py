"""TickMath spec from mathematics: sqrtPriceX96(t) = sqrt(1.0001^t) * 2^96.
Exhaustive over all ticks using the dump produced by Run.t.sol:test_tickBulk, plus generic vectors.
usage: python3 spec_tickmath.py [--no-run] [seed]"""
import sys, os, json, random, bisect
from math import isqrt
from decimal import Decimal, getcontext
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdio

MIN_T, MAX_T = -887272, 887272
P = 700  # fixed point bits for the true table (~210 decimal digits)
SEED = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 45
rng = random.Random(SEED)
R = mdio.Report("TickMath")


def true_table():
    """returns dict-free arrays: v[t-MIN_T] = floor(true * 2^P) (approx, error << 2^-600 relative)"""
    Rup = isqrt((10001 << (2 * P)) // 10000)
    Rdn = isqrt((10000 << (2 * P)) // 10001)
    n = MAX_T - MIN_T + 1
    v = [0] * n
    x = 1 << (P + 96)
    v[-MIN_T] = x
    for t in range(1, MAX_T + 1):
        x = (x * Rup) >> P
        v[t - MIN_T] = x
    x = 1 << (P + 96)
    for t in range(-1, MIN_T - 1, -1):
        x = (x * Rdn) >> P
        v[t - MIN_T] = x
    return v


def decimal_true(t):
    getcontext().prec = 130
    return (Decimal(10001) / Decimal(10000)) ** (Decimal(t) / 2) * (Decimal(2) ** 96)


def main():
    tree = mdio.TREE
    v = true_table()
    # cross-check iterative table against an independent 130-digit Decimal computation
    for t in [MIN_T, MIN_T + 1, -500000, -1, 0, 1, 77777, 500000, MAX_T - 1, MAX_T] + [rng.randint(MIN_T, MAX_T) for _ in range(40)]:
        d = decimal_true(t)
        it = Decimal(v[t - MIN_T]) / (Decimal(2) ** P)
        R.check(abs(d - it) / d < Decimal(10) ** -110, f"table vs decimal t={t}")
    # constants of the tick domain from 2^-128..2^128
    import math
    getcontext().prec = 130
    lim = Decimal(128) * Decimal(2).ln() / Decimal("1.0001").ln()
    R.check(MAX_T == int(lim) and MIN_T == -int(lim), f"MIN/MAX_TICK vs log_1.0001(2^128)={lim}")

    # produce the exhaustive dump with the compiled code
    import subprocess, glob
    od = os.path.join(tree, "md", "out")
    for f in glob.glob(os.path.join(od, "tickbulk.*.bin")):
        os.remove(f)
    r = subprocess.run(["forge", "test", "--match-test", "test_tickBulk", "-q"], cwd=tree,
                       env=dict(os.environ, MD_TICKBULK="true"), capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    raw = b"".join(open(os.path.join(od, f"tickbulk.{k}.bin"), "rb").read() for k in range(28))
    n = MAX_T - MIN_T + 1
    assert len(raw) == 32 * n, len(raw)
    price = [0] * n
    maxrel = 0.0
    minrel = 0.0
    maxrelhi = 0.0
    maxulp_over = 0
    maxulp_under = 0
    worst = None
    below = 0
    for i in range(n):
        w = int.from_bytes(raw[32 * i:32 * i + 32], "big")
        p = w >> 96
        t0 = (w >> 24) & 0xffffff
        t1 = w & 0xffffff
        t0 = t0 - (1 << 24) if t0 >> 23 else t0
        t1 = t1 - (1 << 24) if t1 >> 23 else t1
        t = i + MIN_T
        price[i] = p
        tv = v[i]
        num = (p << P) - tv
        rel = num / tv
        if rel > maxrel:
            maxrel = rel; worst = t
        minrel = min(minrel, rel)
        ceil_true = -((-tv) >> P)
        d = p - ceil_true
        maxulp_over = max(maxulp_over, d)
        maxulp_under = min(maxulp_under, d)
        if (p << P) < tv:
            below += 1
        # bound: relative error within [-2^-100, 2^-60]... stated below and checked strictly
        # stated bound: true*(1 - 2^-110) <= code <= ceil(true) + true*2^-62
        relhi = ((p - ceil_true) << P) / tv
        maxrelhi = max(maxrelhi, relhi)
        R.check(rel >= -2 ** -110 and relhi <= 2 ** -62, f"price bound t={t} rel={rel} relhi={relhi}")
        # tight per-tick bound: with E = true/2^128 + true^2/2^224 (Q96 units),  -E <= code - true <= 1 + 2E
        E = max((tv >> 128) + ((tv * tv) >> (224 + P)), 1)
        R.check(-E <= (p << P) - tv <= (1 << P) + 2 * E, f"tight price bound t={t} code={p} err={((p << P) - tv) / (1 << P)} E={E / (1 << P)}")
        if t < MAX_T:
            R.check(t0 == t, f"tickAt(price(t))!=t t={t} got {t0}")
        if t > MIN_T:
            R.check(t1 == t - 1, f"tickAt(price(t)-1)!=t-1 t={t} got {t1}")
            R.check(p > price[i - 1], f"not strictly increasing at t={t}")
    R.note(f"max (code - ceil(true))/true = {maxrelhi:.3e}")
    R.note(f"getSqrtPriceAtTick relative error (code/true - 1) in [{minrel:.3e}, {maxrel:.3e}] (max at t={worst}); "
           f"code - ceil(true) in [{maxulp_under}, {maxulp_over}] Q96 units; ticks with code<true: {below}")
    # small-tick absolute check: for |t| <= 2^14 the code is ceil(true) or ceil(true)+small
    R.note(f"price(MIN)={price[0]} price(MAX)={price[-1]}")

    # constants
    res = mdio.run("tmconst", "tm_consts()", [[]] if False else [[0]], 7)  # extra calldata word ignored
    w = res[0][1]
    s24 = lambda x: mdio.s256(x)
    R.check(s24(w[0]) == MIN_T and s24(w[1]) == MAX_T, "MIN/MAX_TICK constant")
    R.check(w[2] == 1 and w[3] == 32767, "tick spacing constants")
    R.check(w[4] == price[0], f"MIN_SQRT_PRICE {w[4]} != price(MIN_TICK) {price[0]}")
    R.check(w[5] == price[-1], f"MAX_SQRT_PRICE {w[5]} != price(MAX_TICK) {price[-1]}")
    R.check(w[6] == w[5] - w[4] - 1, "MAX-MIN-1 threshold")
    # true-value relation of the domain ends: MIN_SQRT_PRICE >= 2^-128 in sqrt, i.e. 2^32 ; MAX <= 2^160
    R.check(price[0] >= 2 ** 32 and price[-1] < 2 ** 160, "sqrt price domain inside [2^32, 2^160)")

    # getSqrtPriceAtTick out-of-domain reverts with InvalidTick
    bad = [MIN_T - 1, MAX_T + 1, -(2 ** 23), 2 ** 23 - 1, MIN_T - 2, MAX_T + 2] + [rng.choice([-1, 1]) * rng.randint(MAX_T + 1, 2 ** 23 - 1) for _ in range(2000)]
    good = [MIN_T, MAX_T, 0, -1, 1]
    rows = [[x] for x in bad + good]
    res = mdio.run("tmprice", "tm_price(int24)", rows, 2)
    for (x,), (rv, w, rawb) in zip(rows, res):
        if MIN_T <= x <= MAX_T:
            R.check(not rv and w[0] == price[x - MIN_T], f"tm_price({x})")
        else:
            R.check(rv and mdio.sel(rawb) == "8b86327a" and mdio.s256(int.from_bytes(rawb[4:36], 'big')) == x,
                    f"tm_price({x}) should revert InvalidTick, got rv={rv} {rawb[:36].hex()}")

    # getTickAtSqrtPrice: random interior prices and domain edges
    rows = []
    MINP, MAXP = price[0], price[-1]
    edge = [0, 1, MINP - 2, MINP - 1, MINP, MINP + 1, MAXP - 2, MAXP - 1, MAXP, MAXP + 1, 2 ** 160 - 1, 2 ** 96, 2 ** 96 - 1, 2 ** 96 + 1]
    rows += [[x] for x in edge]
    for _ in range(60000):
        r = rng.random()
        if r < 0.4:  # uniform inside a random tick interval
            t = rng.randint(MIN_T, MAX_T - 1)
            p = rng.randint(price[t - MIN_T], price[t - MIN_T + 1] - 1)
        elif r < 0.55:  # midpoint
            t = rng.randint(MIN_T, MAX_T - 1)
            p = (price[t - MIN_T] + price[t - MIN_T + 1]) // 2
        elif r < 0.75:  # log-uniform over the domain
            p = rng.randint(MINP, MAXP - 1) >> rng.randint(0, 127)
            p = max(p, MINP)
        elif r < 0.85:  # near the true price (between true and code value)
            t = rng.randint(MIN_T + 1, MAX_T - 1)
            p = -((-v[t - MIN_T]) >> P) + rng.randint(-3, 3)
        else:  # uniform 160-bit (mostly out of range -> revert)
            p = rng.randint(0, 2 ** 160 - 1)
        rows.append([p])
    # ceil(true) table for "true" interpretation
    ceil_true = [-((-x) >> P) for x in v]
    res = mdio.run("tmtick", "tm_tick(uint160)", rows, 2)
    disagree_true = 0
    for (p,), (rv, w, rawb) in zip(rows, res):
        if p < MINP or p >= MAXP:
            R.check(rv and mdio.sel(rawb) == "61487524" and int.from_bytes(rawb[4:36], "big") == p,
                    f"tm_tick({p}) should revert InvalidSqrtPrice, rv={rv} {rawb[:36].hex()}")
            continue
        exp = bisect.bisect_right(price, p) - 1 + MIN_T
        got = mdio.s256(w[0]) if not rv else None
        R.check(not rv and got == exp, f"tm_tick({p}) exp {exp} got {got}")
        expt = bisect.bisect_right(ceil_true, p) - 1 + MIN_T
        if expt != exp:
            disagree_true += 1
    R.note(f"getTickAtSqrtPrice random/edge cases: {len(rows)}; spec uses code price table; vs true-price table "
           f"differs in {disagree_true} cases (all where p lies between true price and code price)")

    # usable ticks for every spacing 1..32767 plus 0 and negatives
    sp = list(range(1, 32768)) + [0]
    res_max = mdio.run("tmmaxu", "tm_maxUsable(int24)", [[s] for s in sp], 2)
    res_min = mdio.run("tmminu", "tm_minUsable(int24)", [[s] for s in sp], 2)
    for s, a, b in zip(sp, res_max, res_min):
        if s == 0:
            R.check(a[0] and b[0] and mdio.panic_code(a[2]) == 0x12, "usable(0) must revert div by zero")
            continue
        emax = (MAX_T // s) * s  # largest multiple of s <= MAX_TICK
        emin = -emax              # smallest multiple of s >= MIN_TICK (domain symmetric)
        R.check(not a[0] and mdio.s256(a[1][0]) == emax and emax <= MAX_T and emax + s > MAX_T, f"maxUsable({s})")
        R.check(not b[0] and mdio.s256(b[1][0]) == emin and emin >= MIN_T and emin - s < MIN_T, f"minUsable({s})")
    return R.summary()


if __name__ == "__main__":
    out = main()
    json.dump(out, open(os.path.join(mdio.WD, "..", "res_tickmath.json"), "w"), indent=1)
