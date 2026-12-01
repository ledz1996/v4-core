"""Operand domains of the sensitive opcode sites of src/ (surface-map sensitivity.json ids in comments) as seeded
generators of SrcProbe calls.  Each generator yields (site_id, signature, args) with operands inside the bounds
src/ can produce (the 'reach' field says which bound was applied)."""
import random
from gen import bits, word, limb, W

MIN_TICK, MAX_TICK = -887272, 887272
MIN_SQRT, MAX_SQRT = 4295128739, 1461446703485210103287273052203988822378723970342
Q96, Q128 = 1 << 96, 1 << 128
U160, U128 = (1 << 160) - 1, (1 << 128) - 1


def sqrt_price(rng):
    c = rng.random()
    if c < 0.15:
        return MIN_SQRT + rng.randrange(0, 1 << rng.randrange(1, 40))
    if c < 0.30:
        return MAX_SQRT - 1 - rng.randrange(0, 1 << rng.randrange(1, 40))
    if c < 0.45:
        return max(MIN_SQRT, min(MAX_SQRT - 1, (1 << rng.randrange(33, 160)) + rng.randrange(-3, 4)))
    return max(MIN_SQRT, min(MAX_SQRT - 1, bits(rng, 33, 160)))


def liquidity(rng):
    c = rng.random()
    if c < 0.1:
        return U128 - rng.randrange(0, 4)
    if c < 0.2:
        return 1 << rng.randrange(0, 128)
    return max(1, bits(rng, 1, 128))


def fee(rng):
    return rng.choice([0, 1, 100, 500, 3000, 10000, 999999, 10 ** 6, rng.randrange(0, 10 ** 6 + 1)])


def tick(rng):
    c = rng.random()
    if c < 0.1:
        return rng.choice([MIN_TICK, MAX_TICK, MIN_TICK + 1, MAX_TICK - 1, 0, 1, -1])
    if c < 0.3:
        return rng.choice([-1, 1]) * (1 << rng.randrange(0, 20)) % (MAX_TICK + 1) * rng.choice([-1, 1])
    return rng.randrange(MIN_TICK, MAX_TICK + 1)


def gen_FM_swapfee_in(rng):      # S-FM-01/04, S-SM-02: mulDiv(uint256(-amountRemaining), 1e6 - fee, 1e6)
    amt = rng.choice([bits(rng, 1, 255), 1 << 255, word(rng) % (1 << 255) + 1])
    return ("S-SM-02", "mulDiv(uint256,uint256,uint256)", [amt, 10 ** 6 - fee(rng), 10 ** 6])


def gen_FM_fee_roundup(rng):     # S-SM-03/04: mulDivRoundingUp(amountIn, fee, 1e6 - fee), fee < 1e6
    f = min(fee(rng), 10 ** 6 - 1)
    return ("S-SM-03", "mulDivRoundingUp(uint256,uint256,uint256)", [rng.choice([bits(rng, 1, 256), word(rng)]), f, 10 ** 6 - f])


def gen_amount0(rng):            # S-SPM-08: mulDiv[RoundingUp](L<<96, B-A, B) then / A or divRoundingUp
    a, b = sqrt_price(rng), sqrt_price(rng)
    return ("S-SPM-08", "getAmount0Delta(uint160,uint160,uint128,bool)", [a, b, liquidity(rng), rng.random() < 0.5])


def gen_amount0_raw(rng):        # the mulDiv inside getAmount0Delta, called directly (same operands)
    a, b = sorted((sqrt_price(rng), sqrt_price(rng)))
    sig = rng.choice(["mulDiv(uint256,uint256,uint256)", "mulDivRoundingUp(uint256,uint256,uint256)"])
    return ("S-SPM-08", sig, [liquidity(rng) << 96, b - a, b])


def gen_amount1(rng):            # S-SPM-10/11: mulDiv(L, |A-B|, Q96) + mulmod(L, |A-B|, Q96)
    return ("S-SPM-10", "getAmount1Delta(uint160,uint160,uint128,bool)",
            [sqrt_price(rng), sqrt_price(rng), liquidity(rng), rng.random() < 0.5])


def gen_next_from_amount0(rng):  # S-SPM-02/03/04: product/amount, numerator1/sqrtP, mulDivRoundingUp(n1, sqrtP, n1 +- product)
    add = rng.random() < 0.5
    amt = rng.choice([bits(rng, 1, 255), bits(rng, 1, 128), bits(rng, 1, 96)])
    return ("S-SPM-02", "getNextSqrtPriceFromAmount0RoundingUp(uint160,uint128,uint256,bool)",
            [sqrt_price(rng), liquidity(rng), amt, add])


def gen_next_from_amount1(rng):  # S-SPM-05/06: (amount<<96)/L, mulDiv(amount, Q96, L), divRoundingUp
    add = rng.random() < 0.5
    amt = rng.choice([bits(rng, 1, 160), bits(rng, 161, 255), bits(rng, 1, 255)])
    return ("S-SPM-05", "getNextSqrtPriceFromAmount1RoundingDown(uint160,uint128,uint256,bool)",
            [sqrt_price(rng), liquidity(rng), amt, add])


def gen_position_fees(rng):      # S-POS-02: mulDiv(feeGrowthInside - last (any uint256), liquidity, Q128)
    return ("S-POS-02", "mulDiv(uint256,uint256,uint256)", [word(rng) if rng.random() < 0.5 else bits(rng, 1, 256), liquidity(rng), Q128])


def gen_feegrowth(rng):          # S-UM-02: simpleMulDiv(feeAmount, Q128, liquidity)
    return ("S-UM-02", "simpleMulDiv(uint256,uint256,uint256)", [bits(rng, 0, 255), Q128, liquidity(rng)])


def gen_div_roundup(rng):        # S-UM-01: divRoundingUp(x, y) with the three caller shapes
    c = rng.randrange(3)
    if c == 0:
        n1 = liquidity(rng) << 96
        return ("S-UM-01", "divRoundingUp(uint256,uint256)", [n1, (n1 // sqrt_price(rng) + bits(rng, 1, 250)) & W or 1])
    if c == 1:
        return ("S-UM-01", "divRoundingUp(uint256,uint256)", [bits(rng, 1, 160) << 96, liquidity(rng)])
    return ("S-UM-01", "divRoundingUp(uint256,uint256)", [rng.choice([bits(rng, 1, 256), word(rng)]), sqrt_price(rng)])


def gen_sqrt_at_tick(rng):       # S-TM-01..04: signextend/sar, 20 MUL by 128-bit constants, div(not(0), price), shr
    return ("S-TM-02", "getSqrtPriceAtTick(int24)", [tick(rng)])


def gen_tick_at_sqrt(rng):       # S-TM-05..08, S-BM-01
    return ("S-TM-07", "getTickAtSqrtPrice(uint160)", [sqrt_price(rng)])


def gen_compress(rng):           # S-TB-01: sdiv/smod on sign-extended int24 tick, spacing 1..32767
    sp = rng.choice([1, 2, 10, 60, 200, 32767, rng.randrange(1, 32768)])
    return ("S-TB-01", "compress(int24,int24)", [tick(rng), sp])


def gen_max_liq(rng):            # S-POOL-11: sdiv/smod(MIN_TICK, spacing), div(2^128-1, numTicks)
    return ("S-POOL-11", "tickSpacingToMaxLiquidityPerTick(int24)", [rng.choice([1, 2, 60, 32767, rng.randrange(1, 32768)])])


def gen_usable(rng):             # S-TM (maxUsableTick/minUsableTick): sdiv(const, spacing) * spacing
    sp = rng.randrange(1, 32768)
    return ("S-TM-usable", rng.choice(["maxUsableTick(int24)", "minUsableTick(int24)"]), [sp])


def gen_bitmath(rng):            # S-BM-01, S-TB-04
    x = rng.choice([1 << rng.randrange(256), word(rng) or 1, bits(rng, 1, 256)])
    return ("S-BM-01", rng.choice(["mostSignificantBit(uint256)", "leastSignificantBit(uint256)"]), [x])


def gen_swapstep(rng):           # S-SM-01..04 composite
    cur, tgt = sqrt_price(rng), sqrt_price(rng)
    amt = rng.choice([-1, 1]) * rng.choice([bits(rng, 1, 127), bits(rng, 1, 64), bits(rng, 1, 255)])
    return ("S-SM-01", "computeSwapStep(uint160,uint160,uint128,int256,uint24)", [cur, tgt, liquidity(rng), amt, fee(rng)])


def gen_delta(rng):              # S-BD-01, S-LM-01, S-SC-01, S-S0-01: sar/signextend/shl packing
    c = rng.randrange(5)
    i128 = lambda: rng.choice([0, 1, -1, (1 << 127) - 1, -(1 << 127), rng.randrange(-(1 << 127), 1 << 127)])
    i256 = lambda: rng.choice([word(rng), W, 1 << 255, (1 << 255) - 1]) - (1 << 256) * rng.randrange(2)
    wrap = lambda v: v if -(1 << 255) <= v < (1 << 255) else (v % (1 << 256)) - (1 << 256) * ((v % (1 << 256)) >> 255)
    if c == 0:
        return ("S-BD-01", "balanceDeltaAdd(int256,int256)", [wrap(i256()), wrap(i256())])
    if c == 1:
        return ("S-BD-01", "balanceDeltaSub(int256,int256)", [wrap(i256()), wrap(i256())])
    if c == 2:
        return ("S-LM-01", "addDelta(uint128,int128)", [rng.choice([0, U128, bits(rng, 0, 128)]), i128()])
    if c == 3:
        return ("S-S0-01", "slot0Tick(bytes32)", [word(rng)])
    return ("S-S0-01", "slot0SetTick(bytes32,int24)", [word(rng), tick(rng)])


def gen_fee_calc(rng):           # S-PFL-01: mul, div by 1e6
    return ("S-PFL-01", "calculateSwapFee(uint16,uint24)", [rng.randrange(0, 1001), rng.randrange(0, 10 ** 6 + 1)])


def gen_poskey(rng):             # S-POS-01: KECCAK256 over 58 bytes built with overlapping MSTOREs
    return ("S-POS-01", "calculatePositionKey(address,int24,int24,bytes32)",
            [rng.getrandbits(160), tick(rng), tick(rng), word(rng)])


GENS = [gen_FM_swapfee_in, gen_FM_fee_roundup, gen_amount0, gen_amount0_raw, gen_amount1, gen_next_from_amount0,
        gen_next_from_amount1, gen_position_fees, gen_feegrowth, gen_div_roundup, gen_sqrt_at_tick, gen_tick_at_sqrt,
        gen_compress, gen_max_liq, gen_usable, gen_bitmath, gen_swapstep, gen_delta, gen_fee_calc, gen_poskey]
