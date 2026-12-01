# Independent high-level specification of the src/ functions exposed by SrcProbe, written from the text of
# src/libraries/*.sol and src/types/*.sol with python exact integers (no EVM, no limbs).
# Each function returns ('return', [values]) or ('revert', hexdata). Used as a second specification next to the
# mini-EVM run of the probe bytecode on exact integers (evm.ExactOps).
M256 = (1 << 256) - 1
Q96 = 1 << 96
U160 = (1 << 160) - 1
U128 = (1 << 128) - 1
MIN_TICK, MAX_TICK = -887272, 887272
MIN_SQRT_PRICE = 4295128739
MAX_SQRT_PRICE = 1461446703485210103287273052203988822378723970342


class Rev(Exception):
    def __init__(self, data=''):
        self.data = data


def panic(code):
    raise Rev('4e487b71' + '%064x' % code)


SAFECAST = '93dafdf1'


def mulDiv(a, b, d):
    if d == 0:
        raise Rev('')
    q = a * b // d
    if q > M256:
        raise Rev('')
    return q


def mulDivRoundingUp(a, b, d):
    q = mulDiv(a, b, d)
    if (a * b) % d != 0:
        q += 1
        if q > M256:
            raise Rev('')
    return q


def divRoundingUp(x, y):
    if y == 0:
        return 0
    return (x + y - 1) // y


def simpleMulDiv(a, b, d):
    if d == 0:
        return 0
    return ((a * b) & M256) // d


def toUint160(x):
    if x > U160:
        raise Rev(SAFECAST)
    return x


def toInt256(x):
    if x >> 255:
        raise Rev(SAFECAST)
    return x


def getAmount0Delta(A, B, L, roundUp):
    if A > B:
        A, B = B, A
    if A == 0:
        raise Rev('00bfc921')
    n1 = L << 96
    n2 = B - A
    if roundUp:
        return divRoundingUp(mulDivRoundingUp(n1, n2, B), A)
    return mulDiv(n1, n2, B) // A


def getAmount1Delta(A, B, L, roundUp):
    num = abs(A - B)
    amount = (L * num) // Q96
    if roundUp and (L * num) % Q96 > 0:
        amount += 1
    return amount


def getAmount0DeltaSigned(A, B, liq):
    if liq < 0:
        return toInt256(getAmount0Delta(A, B, -liq, False))
    return -toInt256(getAmount0Delta(A, B, liq, True))


def getAmount1DeltaSigned(A, B, liq):
    if liq < 0:
        return toInt256(getAmount1Delta(A, B, -liq, False))
    return -toInt256(getAmount1Delta(A, B, liq, True))


def nextFromAmount0RoundingUp(P, L, amount, add):
    if amount == 0:
        return P
    n1 = L << 96
    if add:
        product = (amount * P) & M256
        if product // amount == P:
            den = (n1 + product) & M256
            if den >= n1:
                return mulDivRoundingUp(n1, P, den) & U160
        if P == 0:
            panic(0x12)
        s = n1 // P + amount
        if s > M256:
            panic(0x11)
        return divRoundingUp(n1, s) & U160
    product = (amount * P) & M256
    if not (product // amount == P and n1 > product):
        raise Rev('f5c787f1')
    den = n1 - product
    return toUint160(mulDivRoundingUp(n1, P, den))


def nextFromAmount1RoundingDown(P, L, amount, add):
    if add:
        if amount <= U160:
            if L == 0:
                panic(0x12)
            quotient = (amount << 96) // L
        else:
            quotient = mulDiv(amount, Q96, L)
        s = P + quotient
        if s > M256:
            panic(0x11)
        return toUint160(s)
    if amount <= U160:
        quotient = divRoundingUp(amount << 96, L)
    else:
        quotient = mulDivRoundingUp(amount, Q96, L)
    if P <= quotient:
        raise Rev('4323a555')
    return P - quotient


def nextFromInput(P, L, amountIn, zeroForOne):
    if P == 0 or L == 0:
        raise Rev('4f2461b8')
    return nextFromAmount0RoundingUp(P, L, amountIn, True) if zeroForOne else nextFromAmount1RoundingDown(P, L, amountIn, True)


def nextFromOutput(P, L, amountOut, zeroForOne):
    if P == 0 or L == 0:
        raise Rev('4f2461b8')
    return nextFromAmount1RoundingDown(P, L, amountOut, False) if zeroForOne else nextFromAmount0RoundingUp(P, L, amountOut, False)


def computeSwapStep(cur, target, L, amountRemaining, feePips):
    MAXF = 10 ** 6
    zeroForOne = cur >= target
    exactIn = amountRemaining < 0
    if exactIn:
        absRem = -amountRemaining
        less = mulDiv(absRem, (MAXF - feePips) & M256, MAXF)
        amountIn = getAmount0Delta(target, cur, L, True) if zeroForOne else getAmount1Delta(cur, target, L, True)
        if less >= amountIn:
            nxt = target
            feeAmount = amountIn if feePips == MAXF else mulDivRoundingUp(amountIn, feePips, (MAXF - feePips) & M256)
        else:
            amountIn = less
            nxt = nextFromInput(cur, L, less, zeroForOne)
            feeAmount = (absRem - amountIn) & M256
        amountOut = getAmount1Delta(nxt, cur, L, False) if zeroForOne else getAmount0Delta(cur, nxt, L, False)
    else:
        amountOut = getAmount1Delta(target, cur, L, False) if zeroForOne else getAmount0Delta(cur, target, L, False)
        if amountRemaining >= amountOut:
            nxt = target
        else:
            amountOut = amountRemaining
            nxt = nextFromOutput(cur, L, amountOut, zeroForOne)
        amountIn = getAmount0Delta(nxt, cur, L, True) if zeroForOne else getAmount1Delta(cur, nxt, L, True)
        feeAmount = mulDivRoundingUp(amountIn, feePips, (MAXF - feePips) & M256)
    return [nxt, amountIn, amountOut, feeAmount]


_K = [0xfffcb933bd6fad37aa2d162d1a594001, 0xfff97272373d413259a46990580e213a, 0xfff2e50f5f656932ef12357cf3c7fdcc,
      0xffe5caca7e10e4e61c3624eaa0941cd0, 0xffcb9843d60f6159c9db58835c926644, 0xff973b41fa98c081472e6896dfb254c0,
      0xff2ea16466c96a3843ec78b326b52861, 0xfe5dee046a99a2a811c461f1969c3053, 0xfcbe86c7900a88aedcffc83b479aa3a4,
      0xf987a7253ac413176f2b074cf7815e54, 0xf3392b0822b70005940c7a398e4b70f3, 0xe7159475a2c29b7443b29c7fa6e889d9,
      0xd097f3bdfd2022b8845ad8f792aa5825, 0xa9f746462d870fdf8a65dc1f90e061e5, 0x70d869a156d2a1b890bb3df62baf32f7,
      0x31be135f97d08fd981231505542fcfa6, 0x9aa508b5b7a84e1c677de54f3e99bc9, 0x5d6af8dedb81196699c329225ee604,
      0x2216e584f5fa1ea926041bedfe98, 0x48a170391f7dc42444e8fa2]


def getSqrtPriceAtTick(tick):
    absTick = abs(tick)
    if absTick > MAX_TICK:
        raise Rev('8b86327a' + '%064x' % (tick & M256))
    price = _K[0] if absTick & 1 else 1 << 128
    for i in range(1, 20):
        if absTick & (1 << i):
            price = (price * _K[i]) >> 128
    if tick > 0:
        price = M256 // price
    return (price + (1 << 32) - 1) >> 32


def getTickAtSqrtPrice(P):
    # NatSpec: "the greatest tick for which getSqrtPriceAtTick(tick) is less than or equal to the input"
    if P < MIN_SQRT_PRICE or P >= MAX_SQRT_PRICE:
        raise Rev('61487524' + '%064x' % P)
    lo, hi = MIN_TICK, MAX_TICK
    while lo < hi:
        mid = (lo + hi + 1) // 2 if (lo + hi + 1) >= 0 else -((-(lo + hi + 1)) // 2)
        mid = (lo + hi + 1) >> 1
        if getSqrtPriceAtTick(mid) <= P:
            lo = mid
        else:
            hi = mid - 1
    return lo


def compress(tick, spacing):
    # TickBitmap L22-27: sdiv(tick, spacing) - slt(smod(tick, spacing), 0); sdiv/smod truncate, smod takes the sign of tick,
    # division by zero gives 0 (EVM). For spacing > 0 this is floor(tick / spacing).
    if spacing == 0:
        return 0
    q = abs(tick) // abs(spacing)
    if (tick < 0) != (spacing < 0):
        q = -q
    r = abs(tick) % abs(spacing)
    if tick < 0:
        r = -r
    return q - (1 if r < 0 else 0)


def position(tick):
    return [tick >> 8, tick & 0xff]


def tickSpacingToMaxLiquidityPerTick(ts):
    minTick = -((887272) // ts) - (1 if 887272 % ts else 0) if ts > 0 else None
    # source: minTick = MIN_TICK / ts (truncating) ; if MIN_TICK % ts != 0 minTick-- ; maxTick = MAX_TICK / ts
    maxTick = 887272 // ts
    numTicks = maxTick - minTick + 1
    return U128 // numTicks


def msb(x):
    if x == 0:
        raise Rev('')
    return x.bit_length() - 1


def lsb(x):
    if x == 0:
        raise Rev('')
    return (x & -x).bit_length() - 1


def addDelta(x, y):
    z = x + y
    if z < 0 or z > U128:
        raise Rev(SAFECAST)
    return z


def absDiff(a, b):
    return abs(a - b)


def s128(v):
    v &= U128
    return v - (1 << 128) if v >> 127 else v


def toInt128FromInt256(x):
    if not -(1 << 127) <= x < (1 << 127):
        raise Rev(SAFECAST)
    return x


def balanceDeltaAdd(a, b):
    a0, a1 = a >> 128, s128(a)
    b0, b1 = b >> 128, s128(b)
    r0, r1 = toInt128FromInt256(a0 + b0), toInt128FromInt256(a1 + b1)
    v = ((r0 << 128) | (r1 & U128)) & M256
    return v - (1 << 256) if v >> 255 else v


def balanceDeltaSub(a, b):
    a0, a1 = a >> 128, s128(a)
    b0, b1 = b >> 128, s128(b)
    r0, r1 = toInt128FromInt256(a0 - b0), toInt128FromInt256(a1 - b1)
    v = ((r0 << 128) | (r1 & U128)) & M256
    return v - (1 << 256) if v >> 255 else v


def toBalanceDeltaRaw(a0, a1):
    v = ((a0 << 128) | (a1 & U128)) & M256
    return v - (1 << 256) if v >> 255 else v


def slot0Tick(packed):
    t = (packed >> 160) & 0xffffff
    return t - (1 << 24) if t >> 23 else t


def maxUsableTick(ts):
    return (887272 // ts) * ts


def minUsableTick(ts):
    return -((887272 // ts) * ts)


def wrap(f, *a):
    try:
        r = f(*a)
    except Rev as e:
        return ('revert', e.data)
    return ('return', r if isinstance(r, list) else [r])


SPEC = {
    'mulDiv': mulDiv, 'mulDivRoundingUp': mulDivRoundingUp, 'divRoundingUp': divRoundingUp, 'simpleMulDiv': simpleMulDiv,
    'getAmount0Delta': getAmount0Delta, 'getAmount1Delta': getAmount1Delta,
    'getAmount0DeltaSigned': getAmount0DeltaSigned, 'getAmount1DeltaSigned': getAmount1DeltaSigned,
    'getNextSqrtPriceFromAmount0RoundingUp': nextFromAmount0RoundingUp,
    'getNextSqrtPriceFromAmount1RoundingDown': nextFromAmount1RoundingDown,
    'getNextSqrtPriceFromInput': nextFromInput, 'getNextSqrtPriceFromOutput': nextFromOutput,
    'computeSwapStep': computeSwapStep, 'getSqrtPriceAtTick': getSqrtPriceAtTick, 'getTickAtSqrtPrice': getTickAtSqrtPrice,
    'compress': compress, 'position': position, 'tickSpacingToMaxLiquidityPerTick': tickSpacingToMaxLiquidityPerTick,
    'mostSignificantBit': msb, 'leastSignificantBit': lsb, 'addDelta': addDelta, 'absDiff': absDiff,
    'balanceDeltaAdd': balanceDeltaAdd, 'balanceDeltaSub': balanceDeltaSub, 'toBalanceDeltaRaw': toBalanceDeltaRaw,
    'balanceDeltaAmount0': lambda d: d >> 128, 'balanceDeltaAmount1': s128, 'slot0Tick': slot0Tick,
    'maxUsableTick': maxUsableTick, 'minUsableTick': minUsableTick,
}


def spec(name, args):
    if name not in SPEC:
        return None
    return wrap(SPEC[name], *args)
