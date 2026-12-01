"""TickBitmap (naive set model), LiquidityMath, SafeCast, ProtocolFeeLibrary, LPFeeLibrary, FixedPoint constants.
usage: python3 spec_misc.py [parts...] [seed]"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdio
from gen import edge_uint, edge_int

SEED = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 45
rng = random.Random(SEED)
MIN_T, MAX_T = -887272, 887272
U = 1 << 256


def fdiv(a, b):  # floor division toward -inf (python //)
    return a // b


def tickbitmap():
    R = mdio.Report("TickBitmap")
    ops = []      # rows: [op, t, s, lte]
    model = []    # parallel: what python expects
    for scen in range(400):
        s = rng.choice([1, 10, 60, 200, 32767, rng.randint(1, 32767)])
        cmin, cmax = -(MAX_T // s), MAX_T // s   # compressed range of usable ticks
        ops.append([0, 0, s, 0]); model.append(("reset",))
        # center near a word boundary (or domain end)
        r = rng.random()
        if r < 0.6:
            w = rng.randint(cmin >> 8, cmax >> 8)
            center = (w << 8) + rng.choice([0, 1, 255, 256, -1, 128])
        elif r < 0.8:
            center = rng.choice([cmin, cmax, 0, -1])
        else:
            center = rng.randint(cmin, cmax)
        center = max(cmin, min(cmax, center))
        lo, hi = max(cmin, center - 600), min(cmax, center + 600)
        flipped = set()
        nflip = rng.choice([0, 1, 2, 5, 20, 60])
        for _ in range(nflip):
            c = rng.randint(lo, hi) if rng.random() < 0.7 else rng.choice([lo, hi, center, center - 1, center + 1, (center >> 8) << 8, ((center >> 8) << 8) + 255])
            c = max(lo, min(hi, c))
            ops.append([1, c * s, s, 0]); model.append(("flip", c * s, s))
            flipped ^= {c}
            if s > 1 and rng.random() < 0.1:  # misaligned flip must revert
                off = rng.randint(1, s - 1)
                if MIN_T <= c * s + off <= MAX_T:
                    ops.append([1, c * s + off, s, 0]); model.append(("misflip", c * s + off, s))
        # check whole words in the window
        for wpos in range(lo >> 8, (hi >> 8) + 1):
            ops.append([3, wpos, s, 0]); model.append(("word", wpos, frozenset(flipped)))
        for _ in range(60):
            c = rng.randint(lo - 2, hi + 2)
            t = c * s + (rng.randint(-(s - 1), s - 1) if s > 1 and rng.random() < 0.5 else 0)
            t = max(MIN_T - 1, min(MAX_T, t))  # swap may query at MIN_TICK-1
            lte = rng.randint(0, 1)
            ops.append([2, t, s, lte]); model.append(("next", t, s, lte, frozenset(flipped)))
    res = mdio.run("tbops", "tb_op(uint256,int24,int24,bool)", ops, 3)
    nnext = 0
    for row, m, (rv, w, raw) in zip(ops, model, res):
        if m[0] in ("reset", "flip"):
            R.check(not rv, f"{m} reverted {raw[:68].hex()}")
        elif m[0] == "misflip":
            t, s = m[1], m[2]
            R.check(rv and raw[:4].hex() == "d4d8f3e6" and mdio.s256(int.from_bytes(raw[4:36], "big")) == t
                    and mdio.s256(int.from_bytes(raw[36:68], "big")) == s, f"misaligned flip {m[1:]} must revert TickMisaligned")
        elif m[0] == "word":
            wpos, fl = m[1], m[2]
            exp = 0
            for c in fl:
                if c >> 8 == wpos:
                    exp |= 1 << (c & 255)
            R.check(not rv and w[2] == exp, f"word {wpos} exp {hex(exp)} got {hex(w[2])}")
        else:
            _, t, s, lte, fl = m
            nnext += 1
            c = fdiv(t, s)  # compress: round toward -inf
            if lte:
                ws = (c >> 8) << 8
                cand = [x for x in fl if ws <= x <= c]
                exp = (max(cand) * s, True) if cand else (ws * s, False)
            else:
                c1 = c + 1
                we = ((c1 >> 8) << 8) + 255
                cand = [x for x in fl if c1 <= x <= we]
                exp = (min(cand) * s, True) if cand else (we * s, False)
            got = (mdio.s256(w[0]), w[1] == 1)
            R.check(not rv and got == exp, f"next(t={t},s={s},lte={lte}) exp {exp} got {got} rv={rv}")
    R.note(f"TickBitmap: {len(ops)} ops, {nnext} next-queries over 400 scenarios")
    # compress and position on random/edge domain
    rows = []
    for _ in range(30000):
        t = edge_int(rng, 24) if rng.random() < 0.5 else rng.randint(MIN_T, MAX_T)
        s = rng.choice([1, 10, 60, 200, 32767]) if rng.random() < 0.5 else rng.randint(1, 32767)
        rows.append([t, s])
    rc = mdio.run("tbcomp", "tb_compress(int24,int24)", rows, 1)
    rp = mdio.run("tbpos", "tb_position(int24)", [[t] for t, s in rows], 2)
    for (t, s), (rv, w, raw), (rv2, w2, raw2) in zip(rows, rc, rp):
        R.check(not rv and mdio.s256(w[0]) == t // s, f"compress({t},{s}) exp {t // s} got {mdio.s256(w[0])}")
        R.check(not rv2 and mdio.s256(w2[0]) == t >> 8 and w2[1] == t & 255, f"position({t})")
    return R.summary()


def liquiditymath():
    R = mdio.Report("LiquidityMath")
    rows = [[edge_uint(rng, 128), edge_int(rng, 128)] for _ in range(40000)]
    rows += [[0, 0], [0, -1], [(1 << 128) - 1, 1], [(1 << 128) - 1, -(1 << 127)], [0, (1 << 127) - 1], [5, -5], [5, -6]]
    res = mdio.run("lmadd", "lm_addDelta(uint128,int128)", rows, 1)
    for (x, y), (rv, w, raw) in zip(rows, res):
        z = x + y
        if 0 <= z < (1 << 128):
            R.check(not rv and w[0] == z, f"addDelta({x},{y}) exp {z} got {w[0]} rv={rv}")
        else:
            R.check(rv and raw[:4].hex() == "93dafdf1", f"addDelta({x},{y}) must revert, got {w[0]}")
    return R.summary()


def safecast():
    R = mdio.Report("SafeCast")
    us = [edge_uint(rng) for _ in range(30000)] + [(1 << k) + d for k in (127, 128, 160, 255) for d in (-1, 0, 1)]
    specs = [
        ("sc_u160(uint256)", us, lambda x: x if x < (1 << 160) else None, False),
        ("sc_u128(uint256)", us, lambda x: x if x < (1 << 128) else None, False),
        ("sc_i256(uint256)", us, lambda x: x if x < (1 << 255) else None, True),
        ("sc_i128u(uint256)", us, lambda x: x if x < (1 << 127) else None, True),
    ]
    i256 = [edge_int(rng, 256) for _ in range(30000)] + [d * (1 << 127) + e for d in (-1, 1) for e in (-1, 0, 1)]
    i128 = [edge_int(rng, 128) for _ in range(30000)] + [-(1 << 127), -1, 0, 1, (1 << 127) - 1]
    specs += [("sc_i128(int256)", i256, lambda x: x if -(1 << 127) <= x < (1 << 127) else None, True),
              ("sc_u128i(int128)", i128, lambda x: x if x >= 0 else None, False)]
    for sig, xs, f, signed in specs:
        res = mdio.run("sc" + sig.split("(")[0], sig, [[x] for x in xs], 1)
        for x, (rv, w, raw) in zip(xs, res):
            e = f(x)
            if e is None:
                R.check(rv and raw[:4].hex() == "93dafdf1", f"{sig}({x}) must revert SafeCastOverflow")
            else:
                g = mdio.s256(w[0]) if signed else w[0]
                R.check(not rv and g == e, f"{sig}({x}) exp {e} got {g}")
    return R.summary()


def protocolfee():
    R = mdio.Report("ProtocolFeeLibrary")
    res = mdio.run("pfc", "pf_consts()", [[0]], 4)
    mx, t0, t1, pips = res[0][1]
    R.check(mx == 1000, f"MAX_PROTOCOL_FEE {mx} (NatSpec: 0.1% = 1000 pips)")
    R.check(pips == 10 ** 6, "PIPS_DENOMINATOR")
    R.check(t0 == mx + 1 and t1 == (mx + 1) << 12, f"thresholds {t0},{t1}")
    xs = list(range(0, 1 << 12)) + [(a << 12) | b for a in list(range(995, 1006)) + [0, 4095] for b in list(range(995, 1006)) + [0, 4095]]
    xs += [rng.randint(0, (1 << 24) - 1) for _ in range(30000)] + [(rng.randint(0, 4095) << 12) for _ in range(5000)]
    rz = mdio.run("pfz", "pf_z(uint24)", [[x] for x in xs], 1)
    ro = mdio.run("pfo", "pf_o(uint24)", [[x] for x in xs], 1)
    rv_ = mdio.run("pfv", "pf_valid(uint24)", [[x] for x in xs], 1)
    for x, a, b, c in zip(xs, rz, ro, rv_):
        z, o = x & 0xfff, x >> 12
        R.check(a[1][0] == z and b[1][0] == o, f"getters({x})")
        R.check(c[1][0] == int(z <= mx and o <= mx), f"isValidProtocolFee({hex(x)}) exp {z <= mx and o <= mx}")
    rows = []
    for p in list(range(0, 1001, 1)):
        for l in [0, 1, 2, 999999, 1000000, 500000, 3000, rng.randint(0, 1000000)]:
            rows.append([p, l])
    rows += [[rng.randint(0, 1000), rng.randint(0, 1000000)] for _ in range(30000)]
    res = mdio.run("pfsf", "pf_swapFee(uint16,uint24)", rows, 1)
    for (p, l), (rv, w, raw) in zip(rows, res):
        # spec from NatSpec: protocolFee + lpFee * (1e6 - protocolFee) / 1e6, rounded up; <= 1e6 for valid inputs
        e = p + -((-(l * (10 ** 6 - p))) // 10 ** 6)
        R.check(not rv and w[0] == e and e <= 10 ** 6, f"calculateSwapFee({p},{l}) exp {e} got {w[0]}")
    # out-of-spec protocol fee input (> 0xfff) is masked: document
    rows = [[p, l] for p in (4095, 4096, 4097, 65535) for l in (0, 1000000)]
    res = mdio.run("pfsf2", "pf_swapFee(uint16,uint24)", rows, 1)
    R.note("calculateSwapFee with protocol fee > 4095 (outside isValidProtocolFee domain): " +
           ", ".join(f"({p},{l})->{w[0]}" for (p, l), (rv, w, raw) in zip(rows, res)))
    return R.summary()


def lpfee():
    R = mdio.Report("LPFeeLibrary")
    res = mdio.run("lpc", "lp_consts()", [[0]], 4)
    dyn, ovr, rmask, mx = res[0][1]
    R.check(dyn == 1 << 23, f"DYNAMIC_FEE_FLAG {hex(dyn)} must be top bit of uint24")
    R.check(ovr == 1 << 22, f"OVERRIDE_FEE_FLAG {hex(ovr)} must be 2nd highest bit")
    R.check(rmask == ((1 << 24) - 1) ^ (1 << 22), f"REMOVE_OVERRIDE_MASK {hex(rmask)} must clear only bit 22")
    R.check(mx == 10 ** 6, "MAX_LP_FEE = 100% = 1e6 pips")
    xs = list(range(999990, 1000011)) + [0, 1, (1 << 24) - 1, 1 << 23, (1 << 23) + 1, (1 << 23) - 1, 1 << 22, (1 << 22) | 1000000,
                                          (1 << 22) | 1000001, (1 << 22) | 3000, (1 << 23) | (1 << 22), (1 << 22) - 1]
    xs += [rng.randint(0, (1 << 24) - 1) for _ in range(20000)] + [rng.randint(0, 1000000) | (1 << 22) for _ in range(5000)] + \
          [rng.randint(0, 1100000) for _ in range(5000)]
    rows = [[x] for x in xs]
    r = {k: mdio.run("lp" + k, f"lp_{k}(uint24)", rows, 2) for k in ["isDyn", "isValid", "validate", "initial", "isOverride", "remove", "removeValidate"]}
    for i, x in enumerate(xs):
        g = {k: r[k][i] for k in r}
        valid = x <= 10 ** 6
        R.check(g["isDyn"][1][0] == int(x == 1 << 23), f"isDynamicFee({hex(x)})")
        R.check(g["isValid"][1][0] == int(valid), f"isValid({hex(x)})")
        tooLarge = lambda rr, v: rr[0] and rr[2][:4].hex() == "14002113" and int.from_bytes(rr[2][4:36], "big") == v
        R.check((not g["validate"][0]) if valid else tooLarge(g["validate"], x), f"validate({hex(x)})")
        if x == 1 << 23:
            R.check(not g["initial"][0] and g["initial"][1][0] == 0, "getInitialLPFee(dynamic)=0")
        else:
            R.check((not g["initial"][0] and g["initial"][1][0] == x) if valid else tooLarge(g["initial"], x), f"getInitialLPFee({hex(x)})")
        R.check(g["isOverride"][1][0] == int(bool(x & (1 << 22))), f"isOverride({hex(x)})")
        rm = x & ~(1 << 22)
        R.check(not g["remove"][0] and g["remove"][1][0] == rm, f"removeOverrideFlag({hex(x)})")
        R.check((not g["removeValidate"][0] and g["removeValidate"][1][0] == rm) if rm <= 10 ** 6 else tooLarge(g["removeValidate"], rm),
                f"removeOverrideFlagAndValidate({hex(x)})")
    res = mdio.run("fpc", "fp_consts()", [[0]], 3)
    R.check(res[0][1] == [96, 1 << 96, 1 << 128], f"FixedPoint constants {res[0][1]}")
    return R.summary()


if __name__ == "__main__":
    what = [a for a in sys.argv[1:] if not a.isdigit()] or ["tickbitmap", "liquiditymath", "safecast", "protocolfee", "lpfee"]
    res = [globals()[w]() for w in what]
    json.dump(res, open(os.path.join(mdio.WD, "..", "res_misc_" + "_".join(what) + ".json"), "w"), indent=1)
    sys.exit(1 if any(r["failures"] for r in res) else 0)
