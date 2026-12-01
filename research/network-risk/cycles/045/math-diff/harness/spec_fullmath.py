"""FullMath, BitMath, UnsafeMath against big-integer mathematics.
usage: python3 spec_fullmath.py [seed]"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdio
from gen import edge_uint

SEED = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 45
rng = random.Random(SEED)
U = 1 << 256
out = {}


def fullmath():
    R = mdio.Report("FullMath")
    rows = []
    for _ in range(60000):
        r = rng.random()
        a = edge_uint(rng); b = edge_uint(rng)
        prod = a * b
        hi = prod >> 256
        if r < 0.25:
            d = edge_uint(rng)
        elif r < 0.45:  # denominator near the high word (overflow boundary)
            d = (hi + rng.randint(-2, 3)) % U
        elif r < 0.6:  # powers of two
            d = 1 << rng.randint(0, 255)
        elif r < 0.75:  # odd
            d = edge_uint(rng) | 1
        elif r < 0.85:  # product near 2^512, d near max
            a = U - 1 - rng.randint(0, 1000); b = U - 1 - rng.randint(0, 1000)
            d = U - 1 - rng.randint(0, 1000)
        elif r < 0.92:  # exact divisions
            d = edge_uint(rng) or 1
            q = rng.getrandbits(rng.randint(1, 256))
            a, b = q, d
            if rng.random() < 0.5:
                a, b = d, q
            d = d  # a*b/d exact
        else:  # results exactly at 2^256-1 boundary
            d = edge_uint(rng) or 1
            target = U - 1 - rng.randint(0, 2)
            n = target * d + rng.randint(0, d - 1)
            # pick a, b with a*b ~ n : a = n // b
            b = (1 << 255) | rng.getrandbits(255)
            a = min(n // b, U - 1)
        rows.append([a, b, d])
    rows += [[0, 0, 0], [1, 1, 0], [U - 1, U - 1, U - 1], [U - 1, U - 1, U - 2], [U - 1, 1, 1], [U - 1, 2, 2],
             [U - 1, 2, 1], [2 ** 128, 2 ** 128, 1], [2 ** 128, 2 ** 128, 2], [U - 1, U - 1, 1]]
    for sig, up in [("fm_mulDiv(uint256,uint256,uint256)", False), ("fm_mulDivUp(uint256,uint256,uint256)", True)]:
        res = mdio.run("fm" + str(int(up)), sig, rows, 1)
        nrev = sum(1 for x in res if x[0]); nhi = sum(1 for (a, b, d) in rows if a * b >= U and d and (a * b) // d < U)
        R.note(f"{sig}: {len(rows)} cases, {nrev} reverted, {nhi} non-reverting with 512-bit product")
        for (a, b, d), (rv, w, raw) in zip(rows, res):
            if d == 0:
                R.check(rv, f"{sig} d=0 must revert {a},{b}")
                continue
            q = (a * b) // d if not up else -((-(a * b)) // d)
            if q >= U:
                R.check(rv, f"{sig}({a},{b},{d}) must revert (q>=2^256)")
            else:
                R.check(not rv and w[0] == q, f"{sig}({a},{b},{d}) exp {q} got {None if rv else w[0]} rv={rv}")
    return R.summary()


def bitmath():
    R = mdio.Report("BitMath")
    xs = [0] + [1 << i for i in range(256)] + [(1 << i) | (1 << j) for i in range(256) for j in range(i)]
    xs += [edge_uint(rng) for _ in range(30000)] + [rng.getrandbits(256) for _ in range(10000)]
    rows = [[x] for x in xs]
    for name, sig, f in [("bmmsb", "bm_msb(uint256)", lambda x: x.bit_length() - 1),
                         ("bmlsb", "bm_lsb(uint256)", lambda x: (x & -x).bit_length() - 1)]:
        res = mdio.run(name, sig, rows, 1)
        for (x,), (rv, w, raw) in zip(rows, res):
            if x == 0:
                R.check(rv, f"{sig}(0) must revert")
            else:
                R.check(not rv and w[0] == f(x), f"{sig}({hex(x)}) exp {f(x)} got {w[0]}")
    return R.summary()


def unsafemath():
    R = mdio.Report("UnsafeMath")
    rows = [[edge_uint(rng), edge_uint(rng)] for _ in range(30000)] + [[0, 0], [5, 0], [U - 1, 1], [U - 1, U - 1], [U - 1, 2]]
    res = mdio.run("umdiv", "um_divUp(uint256,uint256)", rows, 1)
    for (x, y), (rv, w, raw) in zip(rows, res):
        exp = 0 if y == 0 else -((-x) // y)  # ceil(x/y); y==0 -> 0 per NatSpec
        R.check(not rv and w[0] == exp, f"divRoundingUp({x},{y}) exp {exp} got {w[0]}")
    rows = [[edge_uint(rng), edge_uint(rng), edge_uint(rng)] for _ in range(30000)] + \
           [[rng.getrandbits(128), rng.getrandbits(128), edge_uint(rng)] for _ in range(10000)] + [[1, 1, 0]]
    res = mdio.run("umsmd", "um_simpleMulDiv(uint256,uint256,uint256)", rows, 1)
    nover = 0
    for (a, b, d), (rv, w, raw) in zip(rows, res):
        # NatSpec: floor(a*b/d), no overflow checks, d==0 -> 0. Spec for a*b < 2^256 is exact; otherwise EVM wrap.
        if a * b < U:
            exp = 0 if d == 0 else (a * b) // d
        else:
            nover += 1
            exp = 0 if d == 0 else ((a * b) % U) // d
        R.check(not rv and w[0] == exp, f"simpleMulDiv({a},{b},{d}) exp {exp} got {w[0]}")
    R.note(f"simpleMulDiv: {nover} cases with a*b >= 2^256 checked against mod-2^256 semantics (NatSpec: unchecked)")
    return R.summary()


if __name__ == "__main__":
    what = [a for a in sys.argv[1:] if not a.isdigit()] or ["fullmath", "bitmath", "unsafemath"]
    res = [globals()[w]() for w in what]
    json.dump(res, open(os.path.join(mdio.WD, "..", "res_" + "_".join(what) + ".json"), "w"), indent=1)
    sys.exit(1 if any(r["failures"] for r in res) else 0)
