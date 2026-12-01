"""Negative controls: apply one small fault to a second private copy (tree_mut) and show the spec for that
library fails. usage: python3 mutate.py [ids...]"""
import sys, os, shutil, subprocess, json
WD = os.path.dirname(os.path.abspath(__file__))
MD = os.path.abspath(os.path.join(WD, ".."))
SRC = "/home/user/v4-core/src"
MUT = os.path.join(MD, "tree_mut")
L = "src/libraries/"

MUTANTS = [
    # id, file, old, new, spec command (args to python3)
    ("tickmath_const", L + "TickMath.sol", "0xfff97272373d413259a46990580e213a", "0xfff97272373d413259a46991580e213a", ["spec_tickmath.py"]),
    ("tickmath_cmp", L + "TickMath.sol", "getSqrtPriceAtTick(tickHi) <= sqrtPriceX96", "getSqrtPriceAtTick(tickHi) < sqrtPriceX96", ["spec_tickmath.py"]),
    ("tickmath_maxconst", L + "TickMath.sol", "uint160 internal constant MAX_SQRT_PRICE = 1461446703485210103287273052203988822378723970342;",
     "uint160 internal constant MAX_SQRT_PRICE = 1461446703485210103287273052203988822378723970343;", ["spec_tickmath.py"]),
    ("bitmath_mask", L + "BitMath.sol", "r := or(r, shl(5, lt(0xffffffff, shr(r, x))))", "r := or(r, shl(5, lt(0xfffffff, shr(r, x))))", ["spec_fullmath.py", "bitmath"]),
    ("bitmath_lsb", L + "BitMath.sol", "0x001f0d1e100c1d070f090b19131c1706010e11080a1a141802121b1503160405", "0x001f0d1e100c1d070f090b19131c1706010e11080a1a141802121b1503160406", ["spec_fullmath.py", "bitmath"]),
    ("fullmath_round", L + "FullMath.sol", "if (mulmod(a, b, denominator) != 0) {", "if (mulmod(a, b, denominator) > 1) {", ["spec_fullmath.py", "fullmath"]),
    ("fullmath_inv", L + "FullMath.sol", "inv *= 2 - denominator * inv; // inverse mod 2**256", "", ["spec_fullmath.py", "fullmath"]),
    ("unsafemath_round", L + "UnsafeMath.sol", "z := add(div(x, y), gt(mod(x, y), 0))", "z := add(div(x, y), gt(mod(x, y), 1))", ["spec_fullmath.py", "unsafemath"]),
    ("sqrt_a0_round", L + "SqrtPriceMath.sol", "? UnsafeMath.divRoundingUp(FullMath.mulDivRoundingUp(numerator1, numerator2, sqrtPriceBX96), sqrtPriceAX96)",
     "? FullMath.mulDivRoundingUp(numerator1, numerator2, sqrtPriceBX96) / sqrtPriceAX96", ["spec_sqrtprice.py"]),
    ("sqrt_a1_round", L + "SqrtPriceMath.sol", "amount1 := add(amount1, and(gt(mulmod(_liquidity, numerator, denominator), 0), roundUp))",
     "amount1 := add(amount1, and(gt(mulmod(_liquidity, numerator, denominator), 1), roundUp))", ["spec_sqrtprice.py"]),
    ("sqrt_next1_round", L + "SqrtPriceMath.sol", "? UnsafeMath.divRoundingUp(amount << FixedPoint96.RESOLUTION, liquidity)",
     "? (amount << FixedPoint96.RESOLUTION) / liquidity", ["spec_sqrtprice.py"]),
    ("sqrt_next0_cmp", L + "SqrtPriceMath.sol", "gt(numerator1, product)", "iszero(lt(numerator1, product))", ["spec_sqrtprice.py"]),
    ("swap_fee_round", L + "SwapMath.sol", "feeAmount = FullMath.mulDivRoundingUp(amountIn, _feePips, MAX_SWAP_FEE - _feePips);",
     "feeAmount = FullMath.mulDiv(amountIn, _feePips, MAX_SWAP_FEE - _feePips);", ["spec_swapmath.py"]),
    ("swap_cmp", L + "SwapMath.sol", "if (uint256(amountRemaining) >= amountOut) {", "if (uint256(amountRemaining) + 1 >= amountOut) {", ["spec_swapmath.py"]),
    ("swap_target", L + "SwapMath.sol", "let nextOrLimit := xor(lt(sqrtPriceNextX96, sqrtPriceLimitX96), and(zeroForOne, 0x1))",
     "let nextOrLimit := xor(iszero(gt(sqrtPriceNextX96, sqrtPriceLimitX96)), and(zeroForOne, 0x1))", ["spec_swapmath.py"]),
    ("swap_target2", L + "SwapMath.sol", "let nextOrLimit := xor(lt(sqrtPriceNextX96, sqrtPriceLimitX96), and(zeroForOne, 0x1))",
     "let nextOrLimit := xor(lt(sqrtPriceNextX96, sqrtPriceLimitX96), and(zeroForOne, 0x0))", ["spec_swapmath.py", "target"]),
    ("liq_mask", L + "LiquidityMath.sol", "if shr(128, z) {", "if shr(129, z) {", ["spec_misc.py", "liquiditymath"]),
    ("safecast_cmp", L + "SafeCast.sol", "if (x >= 1 << 127) SafeCastOverflow", "if (x > 1 << 127) SafeCastOverflow", ["spec_misc.py", "safecast"]),
    ("bitmap_mask", L + "TickBitmap.sol", "uint256 mask = type(uint256).max >> (uint256(type(uint8).max) - bitPos);",
     "uint256 mask = type(uint256).max >> (uint256(type(uint8).max) - bitPos + 1);", ["spec_misc.py", "tickbitmap"]),
    ("bitmap_compress", L + "TickBitmap.sol", "slt(smod(tick, tickSpacing), 0)", "slt(smod(tick, tickSpacing), 1)", ["spec_misc.py", "tickbitmap"]),
    ("protofee_thresh", L + "ProtocolFeeLibrary.sol", "uint24 internal constant FEE_1_THRESHOLD = 1001 << 12;", "uint24 internal constant FEE_1_THRESHOLD = 1002 << 12;", ["spec_misc.py", "protocolfee"]),
    ("protofee_round", L + "ProtocolFeeLibrary.sol", "swapFee := sub(add(self, lpFee), div(numerator, PIPS_DENOMINATOR))",
     "swapFee := sub(add(self, lpFee), div(add(numerator, 1), PIPS_DENOMINATOR))", ["spec_misc.py", "protocolfee"]),
    ("lpfee_valid", L + "LPFeeLibrary.sol", "return self <= MAX_LP_FEE;", "return self < MAX_LP_FEE;", ["spec_misc.py", "lpfee"]),
    ("lpfee_mask", L + "LPFeeLibrary.sol", "uint24 public constant REMOVE_OVERRIDE_MASK = 0xBFFFFF;", "uint24 public constant REMOVE_OVERRIDE_MASK = 0x3FFFFF;", ["spec_misc.py", "lpfee"]),
    ("fp96", L + "FixedPoint96.sol", "uint256 internal constant Q96 = 0x1000000000000000000000000;", "uint256 internal constant Q96 = 0x1000000000000000000000001;", ["spec_sqrtprice.py", "deltas"]),
]


def setup():
    if not os.path.isdir(MUT):
        os.makedirs(MUT)
        shutil.copytree(SRC, os.path.join(MUT, "src"))
        for f in ["foundry.toml", "remappings.txt"]:
            shutil.copy(os.path.join(MD, "tree", f), os.path.join(MUT, f))
        os.symlink("/home/user/v4-core/lib", os.path.join(MUT, "lib"))
        os.makedirs(os.path.join(MUT, "md", "in")); os.makedirs(os.path.join(MUT, "md", "out"))
        os.makedirs(os.path.join(MUT, "test", "md"))
    for f in ["H.sol", "Run.t.sol", "Halmos.t.sol"]:
        shutil.copy(os.path.join(WD, f), os.path.join(MUT, "test", "md", f))


def run(mid, fil, old, new, cmd):
    path = os.path.join(MUT, fil)
    orig = open(os.path.join("/home/user/v4-core", fil)).read()
    assert orig.count(old) == 1, (mid, "pattern not unique/absent")
    open(path, "w").write(orig.replace(old, new))
    try:
        b = subprocess.run(["forge", "build"], cwd=MUT, capture_output=True, text=True)
        if b.returncode != 0:
            return {"id": mid, "detected": None, "summary": ["BUILD FAILED"], "example": [b.stdout[-500:] + b.stderr[-500:]]}
        r = subprocess.run(["python3", os.path.join(WD, cmd[0])] + cmd[1:] + ["45"], cwd=WD,
                           env=dict(os.environ, MD_TREE=MUT), capture_output=True, text=True, timeout=3000)
        out = r.stdout + r.stderr
        summ = [l for l in out.splitlines() if " checks, " in l]
        failed = r.returncode != 0 or any(not l.endswith(" 0 failures") for l in summ)
        firsts = [l for l in out.splitlines() if "FAIL" in l][:2]
        if not summ:
            firsts = out.splitlines()[-5:]
        return {"id": mid, "file": fil, "old": old, "new": new, "spec": " ".join(cmd), "detected": failed,
                "summary": summ, "example": firsts}
    finally:
        open(path, "w").write(orig)


if __name__ == "__main__":
    setup()
    ids = sys.argv[1:]
    resp = os.path.join(MD, "res_mutants.json")
    allres = json.load(open(resp)) if os.path.exists(resp) else {}
    for m in MUTANTS:
        if ids and m[0] not in ids:
            continue
        r = run(*m)
        allres[m[0]] = r
        print(("DETECTED " if r["detected"] else "SURVIVED ") + m[0], r["summary"], (r["example"] or [""])[0][:300], flush=True)
        json.dump(allres, open(resp, "w"), indent=1)
