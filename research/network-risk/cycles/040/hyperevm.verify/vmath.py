"""Pool arithmetic for the hyperevm verifier, transcribed line by line from src/libraries of this repository
(TickMath.sol:59-114, FullMath.sol mulDiv and mulDivRoundingUp, UnsafeMath.sol divRoundingUp, SqrtPriceMath.sol:188-255,
Pool.sol:488-511, Position.sol:82-98). Every step is done modulo 2^256 as the EVM does. Shares no code with tools/opdiff/v4math.py."""
U = 1 << 256; MASK = U - 1
def mulmod(a, b, n): return (a * b) % n if n else 0
def mulDiv(a, b, den):
    prod0 = (a * b) & MASK
    mm = mulmod(a, b, MASK)
    prod1 = (mm - prod0 - (1 if mm < prod0 else 0)) & MASK
    if not den > prod1: raise ArithmeticError("mulDiv require")
    if prod1 == 0: return prod0 // den
    rem = mulmod(a, b, den)
    prod1 = (prod1 - (1 if rem > prod0 else 0)) & MASK
    prod0 = (prod0 - rem) & MASK
    twos = ((0 - den) & MASK) & den
    den //= twos
    prod0 //= twos
    twos = ((((0 - twos) & MASK) // twos) + 1) & MASK
    prod0 |= (prod1 * twos) & MASK
    inv = ((3 * den) & MASK) ^ 2
    for _ in range(6): inv = (inv * ((2 - den * inv) & MASK)) & MASK
    return (prod0 * inv) & MASK
def mulDivRoundingUp(a, b, den):
    r = mulDiv(a, b, den)
    if mulmod(a, b, den) != 0:
        r = (r + 1) & MASK
        if not r > 0: raise ArithmeticError("mulDivRoundingUp require")
    return r
def divRoundingUp(x, y): return x // y + (1 if x % y > 0 else 0)
_K = [0xfff97272373d413259a46990580e213a, 0xfff2e50f5f656932ef12357cf3c7fdcc, 0xffe5caca7e10e4e61c3624eaa0941cd0, 0xffcb9843d60f6159c9db58835c926644,
      0xff973b41fa98c081472e6896dfb254c0, 0xff2ea16466c96a3843ec78b326b52861, 0xfe5dee046a99a2a811c461f1969c3053, 0xfcbe86c7900a88aedcffc83b479aa3a4,
      0xf987a7253ac413176f2b074cf7815e54, 0xf3392b0822b70005940c7a398e4b70f3, 0xe7159475a2c29b7443b29c7fa6e889d9, 0xd097f3bdfd2022b8845ad8f792aa5825,
      0xa9f746462d870fdf8a65dc1f90e061e5, 0x70d869a156d2a1b890bb3df62baf32f7, 0x31be135f97d08fd981231505542fcfa6, 0x9aa508b5b7a84e1c677de54f3e99bc9,
      0x5d6af8dedb81196699c329225ee604, 0x2216e584f5fa1ea926041bedfe98, 0x48a170391f7dc42444e8fa2]
def getSqrtPriceAtTick(tick):
    absTick = -tick if tick < 0 else tick
    if absTick > 887272: raise ArithmeticError("InvalidTick")
    price = (1 << 128) ^ ((((1 << 128) ^ 0xfffcb933bd6fad37aa2d162d1a594001) * (absTick & 1)) & MASK)
    for i, k in enumerate(_K):
        if absTick & (2 << i): price = ((price * k) & MASK) >> 128
    if tick > 0: price = MASK // price
    return ((price + ((1 << 32) - 1)) & MASK) >> 32
def getAmount0Delta(a, b, liq, roundUp):
    if a > b: a, b = b, a
    if a & ((1 << 160) - 1) == 0: raise ArithmeticError("InvalidPrice")
    n1 = (liq << 96) & MASK; n2 = (b - a) & MASK
    return divRoundingUp(mulDivRoundingUp(n1, n2, b), a) if roundUp else mulDiv(n1, n2, b) // a
def getAmount1Delta(a, b, liq, roundUp):
    num = abs(a - b); den = 1 << 96
    amt = mulDiv(liq, num, den)
    return amt + (1 if (mulmod(liq, num, den) > 0 and roundUp) else 0)
def principal(tick, sqrtP, tl, tu, liq, roundUp):
    """Token amounts for `liq` in [tl, tu) at the pool price, per Pool.sol:206-241. roundUp is True for an addition."""
    if tick < tl: return getAmount0Delta(getSqrtPriceAtTick(tl), getSqrtPriceAtTick(tu), liq, roundUp), 0
    if tick < tu: return getAmount0Delta(sqrtP, getSqrtPriceAtTick(tu), liq, roundUp), getAmount1Delta(getSqrtPriceAtTick(tl), sqrtP, liq, roundUp)
    return 0, getAmount1Delta(getSqrtPriceAtTick(tl), getSqrtPriceAtTick(tu), liq, roundUp)
def feeGrowthInside(tick, tl, tu, g0, g1, lo, up):
    """lo and up are (feeGrowthOutside0, feeGrowthOutside1) of the lower and upper tick; Pool.sol:488-511."""
    if tick < tl: return (lo[0] - up[0]) & MASK, (lo[1] - up[1]) & MASK
    if tick >= tu: return (up[0] - lo[0]) & MASK, (up[1] - lo[1]) & MASK
    return (g0 - lo[0] - up[0]) & MASK, (g1 - lo[1] - up[1]) & MASK
def feesOwed(fgi, last, liq): return mulDiv((fgi - last) & MASK, liq, 1 << 128)
def slot0(wd):
    sp = wd & ((1 << 160) - 1); t = (wd >> 160) & 0xffffff; t = t - (1 << 24) if t >> 23 else t
    return sp, t, (wd >> 184) & 0xffffff, (wd >> 208) & 0xffffff
if __name__ == "__main__":
    # the two constants the source states for its own function (TickMath.sol:31-33)
    assert getSqrtPriceAtTick(-887272) == 4295128739 and getSqrtPriceAtTick(887272) == 1461446703485210103287273052203988822378723970342
    assert getSqrtPriceAtTick(0) == 1 << 96
    import random; random.seed(40)
    bad = 0
    for _ in range(200000):
        a = random.getrandbits(random.choice([64, 128, 160, 224, 256])); b = random.getrandbits(random.choice([64, 128, 160, 256])); d = random.getrandbits(random.choice([96, 128, 160, 256])) or 1
        if a * b // d >= U: continue
        if mulDiv(a, b, d) != a * b // d: bad += 1
    print("mulDiv as written against floor(a*b/d) on 200000 random triples: mismatches", bad)
