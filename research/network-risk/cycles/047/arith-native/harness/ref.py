"""Exact-integer reference for the SrcProbe functions, transcribed from /home/user/v4-core/src
(this checkout only).  Every function returns ("ok", [abi words...]) or ("revert", selector_or_None).
The transcription follows the source line by line, with python ints and explicit 256-bit wrapping
where the Solidity is unchecked or assembly.  Checked Solidity arithmetic raises Panic.
"""
M = (1 << 256) - 1
B255 = 1 << 255
MASK160 = (1 << 160) - 1
MASK128 = (1 << 128) - 1


class Revert(Exception):
    def __init__(self, sel=None):
        self.sel = sel


def u(x):
    return x & M


def s(x):  # to signed
    x &= M
    return x - (1 << 256) if x >> 255 else x


class Exact:
    """EVM specification on python integers."""
    name = "python-exact"

    @staticmethod
    def signextend(b, x):
        if b >= 31:
            return x & M
        bit = 8 * b + 7
        x &= (1 << (bit + 1)) - 1
        if x >> bit:
            x |= M ^ ((1 << (bit + 1)) - 1)
        return x

    @staticmethod
    def sar(n, x):
        return u(s(x) >> n) if n < 256 else (M if x >> 255 else 0)

    @staticmethod
    def shl(n, x):
        return u(x << n) if n < 256 else 0

    @staticmethod
    def shr(n, x):
        return (x & M) >> n if n < 256 else 0

    @staticmethod
    def div(a, b):
        return 0 if b == 0 else a // b

    @staticmethod
    def mod(a, b):
        return 0 if b == 0 else a % b

    @staticmethod
    def sdiv(a, b):
        a, b = s(a), s(b)
        if b == 0:
            return 0
        q = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            q = -q
        return u(q)

    @staticmethod
    def smod(a, b):
        a, b = s(a), s(b)
        if b == 0:
            return 0
        r = abs(a) % abs(b)
        return u(-r if a < 0 else r)

    @staticmethod
    def mulmod(a, b, n):
        return 0 if n == 0 else (a * b) % n

    @staticmethod
    def mul(a, b):
        return (a * b) & M

    @staticmethod
    def byte(i, x):
        return (x >> (8 * (31 - i))) & 0xFF if i < 32 else 0


KERN = Exact      # swapped by the differential driver for a port of an engine kernel
OPLOG = None      # when a list, every kernel call is appended as (op, args, result)


def _k(op, *args):
    r = getattr(KERN, op)(*args)
    if OPLOG is not None:
        OPLOG.append((op, args, r))
    return r


def signextend(b, x):
    return _k("signextend", b, x & M)


def sar(n, x):
    return _k("sar", n, x & M)


def shl(n, x):
    return _k("shl", n, x & M)


def shr(n, x):
    return _k("shr", n, x & M)


def div(a, b):
    return _k("div", a, b)


def mod(a, b):
    return _k("mod", a, b)


def sdiv(a, b):
    return _k("sdiv", a, b)


def smod(a, b):
    return _k("smod", a, b)


def mulmod(a, b, n):
    return _k("mulmod", a, b, n)


def mul(a, b):
    return _k("mul", a & M, b & M)


def byte(i, x):
    return _k("byte", i, x)


# ---------------------------------------------------------------- FullMath / UnsafeMath
def mulDiv(a, b, d):
    prod0 = mul(a, b)
    mm = mulmod(a, b, M)
    prod1 = u(u(mm - prod0) - (1 if mm < prod0 else 0))
    if not d > prod1:
        raise Revert(None)
    if prod1 == 0:
        return div(prod0, d)
    remainder = mulmod(a, b, d)
    prod1 = u(prod1 - (1 if remainder > prod0 else 0))
    prod0 = u(prod0 - remainder)
    twos = u(0 - d) & d
    d = div(d, twos)
    prod0 = div(prod0, twos)
    twos = u(div(u(0 - twos), twos) + 1)
    prod0 |= mul(prod1, twos)
    inv = mul(3, d) ^ 2
    for _ in range(6):
        inv = mul(inv, u(2 - mul(d, inv)))
    return mul(prod0, inv)


def mulDivRoundingUp(a, b, d):
    r = mulDiv(a, b, d)
    if mulmod(a, b, d) != 0:
        r = u(r + 1)
        if not r > 0:
            raise Revert(None)
    return r


def divRoundingUp(x, y):
    return u(div(x, y) + (1 if mod(x, y) > 0 else 0))


def simpleMulDiv(a, b, d):
    return div(mul(a, b), d)


# ---------------------------------------------------------------- BitMath
def mostSignificantBit(x):
    if not x > 0:
        raise Revert(None)
    r = shl(7, 1 if 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF < x else 0)
    r |= shl(6, 1 if 0xFFFFFFFFFFFFFFFF < shr(r, x) else 0)
    r |= shl(5, 1 if 0xFFFFFFFF < shr(r, x) else 0)
    r |= shl(4, 1 if 0xFFFF < shr(r, x) else 0)
    r |= shl(3, 1 if 0xFF < shr(r, x) else 0)
    r |= byte(0x1F & shr(shr(r, x), 0x8421084210842108CC6318C6DB6D54BE),
              0x0706060506020500060203020504000106050205030304010505030400000000)
    return r & 0xFF


def leastSignificantBit(x):
    if not x > 0:
        raise Revert(None)
    x = x & u(0 - x)
    r = shl(5, shr(252, shl(shl(2, shr(250, mul(x, 0xB6DB6DB6DDDDDDDDD34D34D349249249210842108C6318C639CE739CFFFFFFFF))),
                            0x8040405543005266443200005020610674053026020000107506200176117077)))
    r |= byte(div(0xD76453E0, shr(r, x)) & 0x1F,
              0x001F0D1E100C1D070F090B19131C1706010E11080A1A141802121B1503160405)
    return r & 0xFF


# ---------------------------------------------------------------- TickMath
MIN_TICK = -887272
MAX_TICK = 887272
MIN_SQRT_PRICE = 4295128739
MAX_SQRT_PRICE = 1461446703485210103287273052203988822378723970342
MAX_MINUS_MIN_MINUS_ONE = 1461446703485210103287273052203988822378723970342 - 4295128739 - 1
TM_K = [0xfff97272373d413259a46990580e213a, 0xfff2e50f5f656932ef12357cf3c7fdcc, 0xffe5caca7e10e4e61c3624eaa0941cd0,
        0xffcb9843d60f6159c9db58835c926644, 0xff973b41fa98c081472e6896dfb254c0, 0xff2ea16466c96a3843ec78b326b52861,
        0xfe5dee046a99a2a811c461f1969c3053, 0xfcbe86c7900a88aedcffc83b479aa3a4, 0xf987a7253ac413176f2b074cf7815e54,
        0xf3392b0822b70005940c7a398e4b70f3, 0xe7159475a2c29b7443b29c7fa6e889d9, 0xd097f3bdfd2022b8845ad8f792aa5825,
        0xa9f746462d870fdf8a65dc1f90e061e5, 0x70d869a156d2a1b890bb3df62baf32f7, 0x31be135f97d08fd981231505542fcfa6,
        0x9aa508b5b7a84e1c677de54f3e99bc9, 0x5d6af8dedb81196699c329225ee604, 0x2216e584f5fa1ea926041bedfe98,
        0x48a170391f7dc42444e8fa2]


def getSqrtPriceAtTick(tick):
    """tick: python int in int24 range (the ABI decoder rejects dirty words before the library runs)."""
    t = signextend(2, u(tick))
    mask = sar(255, t)
    absTick = mask ^ u(mask + t)
    if absTick > MAX_TICK:
        raise Revert(0x8b86327a)
    price = (1 << 128) ^ mul((1 << 128) ^ 0xfffcb933bd6fad37aa2d162d1a594001, absTick & 1)
    for i, k in enumerate(TM_K):
        if absTick & (2 << i):
            price = shr(128, mul(price, k))
    if s(t) > 0:
        price = div(M, price)
    return shr(32, u(price + ((1 << 32) - 1))) & MASK160


def getTickAtSqrtPrice(p):
    if u(p - MIN_SQRT_PRICE) > MAX_MINUS_MIN_MINUS_ONE:
        raise Revert(0x61487524)
    price = shl(32, p)
    r = price
    msb = mostSignificantBit(r)
    if msb >= 128:
        r = shr(msb - 127, price)
    else:
        r = shl(127 - msb, price)
    log_2 = u((msb - 128) << 64)
    for i in range(63, 49, -1):
        r = shr(127, mul(r, r))
        f = shr(128, r)
        log_2 |= shl(i, f)
        if i != 50:
            r = shr(f, r)
    log_sqrt10001 = mul(log_2, 255738958999603826347141)
    tickLow = s(signextend(2, sar(128, u(log_sqrt10001 - 3402992956809132418596140100660247210))))
    tickHi = s(signextend(2, sar(128, u(log_sqrt10001 + 291339464771989622907027621153398088495))))
    if tickLow == tickHi:
        return tickLow
    return tickHi if getSqrtPriceAtTick(tickHi) <= p else tickLow


def maxUsableTick(ts):
    return s(signextend(2, mul(sdiv(u(MAX_TICK), u(ts)), u(ts))))


def minUsableTick(ts):
    return s(signextend(2, mul(sdiv(u(MIN_TICK), u(ts)), u(ts))))


# ---------------------------------------------------------------- TickBitmap
def compress(tick, ts):
    t = signextend(2, u(tick))
    sp = signextend(2, u(ts))
    c = u(sdiv(t, sp) - (1 if s(smod(t, sp)) < 0 else 0))
    return s(signextend(2, c))  # ABI return of int24 is sign-extended from the low 3 bytes by the encoder


def position(tick):
    t = u(tick)
    wordPos = sar(8, signextend(2, t))
    bitPos = t & 0xFF
    return s(signextend(1, wordPos)), bitPos


# ---------------------------------------------------------------- SqrtPriceMath
def toUint160(x):
    if x & MASK160 != x:
        raise Revert(0x93dafdf1)
    return x


def toInt256(x):
    if x >> 255:
        raise Revert(0x93dafdf1)
    return x


def getNextSqrtPriceFromAmount0RoundingUp(sqrtP, L, amount, add):
    if amount == 0:
        return sqrtP
    numerator1 = shl(96, L)
    if add:
        product = mul(amount, sqrtP)
        if div(product, amount) == sqrtP:
            denominator = u(numerator1 + product)
            if denominator >= numerator1:
                return mulDivRoundingUp(numerator1, sqrtP, denominator) & MASK160
        # checked: numerator1 / sqrtP (panic on zero), + amount (panic on overflow)
        if sqrtP == 0:
            raise Revert(0x4e487b71)
        t = div(numerator1, sqrtP) + amount
        if t > M:
            raise Revert(0x4e487b71)
        return divRoundingUp(numerator1, t) & MASK160
    else:
        product = mul(amount, sqrtP)
        if not (div(product, amount) == (sqrtP & MASK160) and numerator1 > product):
            raise Revert(0xf5c787f1)
        denominator = u(numerator1 - product)
        return toUint160(mulDivRoundingUp(numerator1, sqrtP, denominator))


def getNextSqrtPriceFromAmount1RoundingDown(sqrtP, L, amount, add):
    if add:
        if amount <= MASK160:
            if L == 0:
                raise Revert(0x4e487b71)
            quotient = div(shl(96, amount), L)
        else:
            quotient = mulDiv(amount, 1 << 96, L)
        t = sqrtP + quotient
        if t > M:
            raise Revert(0x4e487b71)
        return toUint160(t)
    else:
        if amount <= MASK160:
            quotient = divRoundingUp(shl(96, amount), L)
        else:
            quotient = mulDivRoundingUp(amount, 1 << 96, L)
        if not (sqrtP & MASK160) > quotient:
            raise Revert(0x4323a555)
        return u(sqrtP - quotient) & MASK160


def getNextSqrtPriceFromInput(sqrtP, L, amountIn, zeroForOne):
    if (sqrtP & MASK160) == 0 or (L & MASK128) == 0:
        raise Revert(0x4f2461b8)
    return (getNextSqrtPriceFromAmount0RoundingUp(sqrtP, L, amountIn, True) if zeroForOne
            else getNextSqrtPriceFromAmount1RoundingDown(sqrtP, L, amountIn, True))


def getNextSqrtPriceFromOutput(sqrtP, L, amountOut, zeroForOne):
    if (sqrtP & MASK160) == 0 or (L & MASK128) == 0:
        raise Revert(0x4f2461b8)
    return (getNextSqrtPriceFromAmount1RoundingDown(sqrtP, L, amountOut, False) if zeroForOne
            else getNextSqrtPriceFromAmount0RoundingUp(sqrtP, L, amountOut, False))


def getAmount0Delta(a, b, L, roundUp):
    if a > b:
        a, b = b, a
    if a & MASK160 == 0:
        raise Revert(0x00bfc921)
    numerator1 = shl(96, L)
    numerator2 = u(b - a)
    if roundUp:
        return divRoundingUp(mulDivRoundingUp(numerator1, numerator2, b), a)
    return div(mulDiv(numerator1, numerator2, b), a)


def absDiff(a, b):
    diff = u((a & MASK160) - (b & MASK160))
    mask = sar(255, diff)
    return mask ^ u(mask + diff)


def getAmount1Delta(a, b, L, roundUp):
    numerator = absDiff(a, b)
    denominator = 1 << 96
    amount1 = mulDiv(L, numerator, denominator)
    return u(amount1 + ((1 if mulmod(L, numerator, denominator) > 0 else 0) & (1 if roundUp else 0)))


def getAmount0DeltaSigned(a, b, liq):
    if liq < 0:
        return toInt256(getAmount0Delta(a, b, u(-liq) & MASK128, False))
    return u(-toInt256(getAmount0Delta(a, b, liq & MASK128, True)))


def getAmount1DeltaSigned(a, b, liq):
    if liq < 0:
        return toInt256(getAmount1Delta(a, b, u(-liq) & MASK128, False))
    return u(-toInt256(getAmount1Delta(a, b, liq & MASK128, True)))


# ---------------------------------------------------------------- SwapMath
def getSqrtPriceTarget(zeroForOne, nxt, limit):
    nxt &= MASK160
    limit &= MASK160
    nextOrLimit = (1 if nxt < limit else 0) ^ (1 if zeroForOne else 0)
    symDiff = nxt ^ limit
    return limit ^ mul(symDiff, nextOrLimit)


def computeSwapStep(cur, target, L, amountRemaining, feePips):
    MAXF = 10 ** 6
    zeroForOne = cur >= target
    exactIn = amountRemaining < 0
    if exactIn:
        arlf = mulDiv(u(-amountRemaining), u(MAXF - feePips), MAXF)
        amountIn = getAmount0Delta(target, cur, L, True) if zeroForOne else getAmount1Delta(cur, target, L, True)
        if arlf >= amountIn:
            nxt = target
            feeAmount = amountIn if feePips == MAXF else mulDivRoundingUp(amountIn, feePips, u(MAXF - feePips))
        else:
            amountIn = arlf
            nxt = getNextSqrtPriceFromInput(cur, L, arlf, zeroForOne)
            feeAmount = u(u(-amountRemaining) - amountIn)
        amountOut = getAmount1Delta(nxt, cur, L, False) if zeroForOne else getAmount0Delta(cur, nxt, L, False)
    else:
        amountOut = getAmount1Delta(target, cur, L, False) if zeroForOne else getAmount0Delta(cur, target, L, False)
        if u(amountRemaining) >= amountOut:
            nxt = target
        else:
            amountOut = u(amountRemaining)
            nxt = getNextSqrtPriceFromOutput(cur, L, amountOut, zeroForOne)
        amountIn = getAmount0Delta(nxt, cur, L, True) if zeroForOne else getAmount1Delta(cur, nxt, L, True)
        feeAmount = mulDivRoundingUp(amountIn, feePips, u(MAXF - feePips))
    return nxt, amountIn, amountOut, feeAmount


# ---------------------------------------------------------------- misc packing
def addDelta(x, y):
    z = u((x & MASK128) + signextend(15, u(y)))
    if shr(128, z):
        raise Revert(0x93dafdf1)
    return z


def toInt128(x256):  # int256 -> int128
    y = signextend(15, x256)
    if y != x256:
        raise Revert(0x93dafdf1)
    return y


def toBalanceDelta(a0, a1):
    return shl(128, u(a0)) | (MASK128 & u(a1))


def balanceDeltaAdd(a, b):
    a, b = u(a), u(b)
    r0 = u(sar(128, a) + sar(128, b))
    r1 = u(signextend(15, a) + signextend(15, b))
    return toBalanceDelta(toInt128(r0), toInt128(r1))


def balanceDeltaSub(a, b):
    a, b = u(a), u(b)
    r0 = u(sar(128, a) - sar(128, b))
    r1 = u(signextend(15, a) - signextend(15, b))
    return toBalanceDelta(toInt128(r0), toInt128(r1))


def calculateSwapFee(pf, lp):
    pf &= 0xFFF
    lp &= 0xFFFFFF
    return u(u(pf + lp) - div(mul(pf, lp), 10 ** 6)) & 0xFFFFFF


def tickSpacingToMaxLiquidityPerTick(ts):
    sp = signextend(2, u(ts))
    minTick = u(sdiv(u(MIN_TICK), sp) - (1 if s(smod(u(MIN_TICK), sp)) < 0 else 0))
    maxTick = sdiv(u(MAX_TICK), sp)
    numTicks = u(u(maxTick - minTick) + 1)
    return div(MASK128, numTicks) & MASK128


def slot0Tick(p):
    return signextend(2, shr(160, p))


def slot0SetTick(p, t):
    return ((M ^ shl(160, 0xFFFFFF)) & p) | shl(160, 0xFFFFFF & u(t))


# ---------------------------------------------------------------- keccak256 (pure python)
_RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B,
       0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088,
       0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
       0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
       0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_M64 = (1 << 64) - 1


def _rol(x, n):
    return ((x << n) | (x >> (64 - n))) & _M64 if n else x


def keccak256(data: bytes) -> bytes:
    rate = 136
    p = bytearray(data) + b"\x01" + b"\x00" * ((-len(data) - 2) % rate) + b"\x80" if (len(data) + 1) % rate else bytearray(data) + b"\x81"
    if (len(data) + 1) % rate == 0:
        p = bytearray(data) + b"\x81"
    A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(p), rate):
        blk = p[off:off + rate]
        for i in range(rate // 8):
            A[i % 5][i // 5] ^= int.from_bytes(blk[8 * i:8 * i + 8], "little")
        for rnd in range(24):
            C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
            D = [C[(x - 1) % 5] ^ _rol(C[(x + 1) % 5], 1) for x in range(5)]
            A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
            Bm = [[0] * 5 for _ in range(5)]
            for x in range(5):
                for y in range(5):
                    Bm[y][(2 * x + 3 * y) % 5] = _rol(A[x][y], _ROT[x][y])
            A = [[Bm[x][y] ^ ((~Bm[(x + 1) % 5][y]) & Bm[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
            A[0][0] ^= _RC[rnd]
    out = b"".join(A[i % 5][i // 5].to_bytes(8, "little") for i in range(4))
    return out


def calculatePositionKey(owner, tl, tu, salt):
    return int.from_bytes(keccak256(owner.to_bytes(20, "big") + (u(tl) & 0xFFFFFF).to_bytes(3, "big")
                                    + (u(tu) & 0xFFFFFF).to_bytes(3, "big") + salt.to_bytes(32, "big")), "big")


# ---------------------------------------------------------------- dispatch table for the probe
def _w(x):
    return [u(x)]


SIGS = {
    "mulDiv(uint256,uint256,uint256)": lambda a, b, d: _w(mulDiv(a, b, d)),
    "mulDivRoundingUp(uint256,uint256,uint256)": lambda a, b, d: _w(mulDivRoundingUp(a, b, d)),
    "divRoundingUp(uint256,uint256)": lambda a, b: _w(divRoundingUp(a, b)),
    "simpleMulDiv(uint256,uint256,uint256)": lambda a, b, d: _w(simpleMulDiv(a, b, d)),
    "mostSignificantBit(uint256)": lambda x: _w(mostSignificantBit(x)),
    "leastSignificantBit(uint256)": lambda x: _w(leastSignificantBit(x)),
    "getSqrtPriceAtTick(int24)": lambda t: _w(getSqrtPriceAtTick(t)),
    "getTickAtSqrtPrice(uint160)": lambda p: _w(getTickAtSqrtPrice(p)),
    "maxUsableTick(int24)": lambda t: _w(maxUsableTick(t)),
    "minUsableTick(int24)": lambda t: _w(minUsableTick(t)),
    "compress(int24,int24)": lambda t, sp: _w(compress(t, sp)),
    "position(int24)": lambda t: [u(position(t)[0]), position(t)[1]],
    "getNextSqrtPriceFromAmount0RoundingUp(uint160,uint128,uint256,bool)":
        lambda p, L, a, f: _w(getNextSqrtPriceFromAmount0RoundingUp(p, L, a, f)),
    "getNextSqrtPriceFromAmount1RoundingDown(uint160,uint128,uint256,bool)":
        lambda p, L, a, f: _w(getNextSqrtPriceFromAmount1RoundingDown(p, L, a, f)),
    "getNextSqrtPriceFromInput(uint160,uint128,uint256,bool)": lambda p, L, a, f: _w(getNextSqrtPriceFromInput(p, L, a, f)),
    "getNextSqrtPriceFromOutput(uint160,uint128,uint256,bool)": lambda p, L, a, f: _w(getNextSqrtPriceFromOutput(p, L, a, f)),
    "getAmount0Delta(uint160,uint160,uint128,bool)": lambda a, b, L, r: _w(getAmount0Delta(a, b, L, r)),
    "getAmount1Delta(uint160,uint160,uint128,bool)": lambda a, b, L, r: _w(getAmount1Delta(a, b, L, r)),
    "getAmount0DeltaSigned(uint160,uint160,int128)": lambda a, b, L: _w(getAmount0DeltaSigned(a, b, L)),
    "getAmount1DeltaSigned(uint160,uint160,int128)": lambda a, b, L: _w(getAmount1DeltaSigned(a, b, L)),
    "absDiff(uint160,uint160)": lambda a, b: _w(absDiff(a, b)),
    "getSqrtPriceTarget(bool,uint160,uint160)": lambda z, n, l: _w(getSqrtPriceTarget(z, n, l)),
    "computeSwapStep(uint160,uint160,uint128,int256,uint24)": lambda c, t, L, a, f: [u(x) for x in computeSwapStep(c, t, L, a, f)],
    "addDelta(uint128,int128)": lambda x, y: _w(addDelta(x, y)),
    "balanceDeltaAdd(int256,int256)": lambda a, b: _w(balanceDeltaAdd(a, b)),
    "balanceDeltaSub(int256,int256)": lambda a, b: _w(balanceDeltaSub(a, b)),
    "balanceDeltaAmount0(int256)": lambda a: _w(sar(128, u(a))),
    "balanceDeltaAmount1(int256)": lambda a: _w(signextend(15, u(a))),
    "toBalanceDeltaRaw(int128,int128)": lambda a, b: _w(toBalanceDelta(a, b)),
    "toInt128FromInt256(int256)": lambda a: _w(toInt128(u(a))),
    "calculateSwapFee(uint16,uint24)": lambda p, l: _w(calculateSwapFee(p, l)),
    "tickSpacingToMaxLiquidityPerTick(int24)": lambda t: _w(tickSpacingToMaxLiquidityPerTick(t)),
    "slot0Tick(bytes32)": lambda p: _w(slot0Tick(p)),
    "slot0SetTick(bytes32,int24)": lambda p, t: _w(slot0SetTick(p, t)),
    "calculatePositionKey(address,int24,int24,bytes32)": lambda o, a, b, sl: _w(calculatePositionKey(o, a, b, sl)),
}


def expect(sig, args):
    """-> ('ok', hexdata) or ('revert', selector|None)"""
    try:
        words = SIGS[sig](*args)
        return ("ok", "0x" + "".join("%064x" % w for w in words))
    except Revert as e:
        return ("revert", e.sel)


if __name__ == "__main__":
    assert keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    assert keccak256(b"a" * 135).hex() and keccak256(b"a" * 136).hex()
    assert getSqrtPriceAtTick(-887272) == 4295128739
    assert getTickAtSqrtPrice(146870458338965608271414022015) == 12345
    assert mulDiv(2 ** 96, 3 * 2 ** 96, 2 ** 100) == 14855280471424563298789490688
    print("ref selftest ok")
