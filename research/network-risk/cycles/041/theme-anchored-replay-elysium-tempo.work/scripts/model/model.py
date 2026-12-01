"""Source-level model of the PoolManager's persistent state changes, written from the Solidity text in
src/ of this checkout (file:line noted at each routine). It never executes bytecode. Assembly blocks are
transcribed operation by operation with the small word helpers below; Solidity-level arithmetic uses
Python integers with the wrap or the revert the source text asks for.

Imports nothing from tools/opdiff or the researcher's directory. Constants of TickMath are pulled from
the source file by regular expression, so a typing slip in a 128 bit constant is not possible."""
import os, re
from vlib import keccak

M = (1 << 256) - 1
T255 = 1 << 255
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "..", "..", "..", "src")


class Revert(Exception):
    pass


def u(x): return x & M
def s(x):
    x &= M
    return x - (1 << 256) if x >= T255 else x
def add(a, b): return (a + b) & M
def sub(a, b): return (a - b) & M
def mul(a, b): return (a * b) & M
def div(a, b): return 0 if b == 0 else a // b
def mod(a, b): return 0 if b == 0 else a % b
def mulmod(a, b, n): return 0 if n == 0 else (a * b) % n
def sdiv(a, b):
    a, b = s(a), s(b)
    if b == 0: return 0
    q = abs(a) // abs(b)
    return u(-q if (a < 0) != (b < 0) else q)
def smod(a, b):
    a, b = s(a), s(b)
    if b == 0: return 0
    r = abs(a) % abs(b)
    return u(-r if a < 0 else r)
def slt(a, b): return 1 if s(a) < s(b) else 0
def sgt(a, b): return 1 if s(a) > s(b) else 0
def lt(a, b): return 1 if a < b else 0
def gt(a, b): return 1 if a > b else 0
def shl(n, x): return 0 if n > 255 else (x << n) & M
def shr(n, x): return 0 if n > 255 else x >> n
def sar(n, x):
    v = s(x)
    if n > 255: return M if v < 0 else 0
    return u(v >> n)
def signextend(b, x):
    if b > 30: return x
    bits = 8 * (b + 1)
    x &= (1 << bits) - 1
    return u(x - (1 << bits)) if x >> (bits - 1) else x
def byte(i, x): return 0 if i > 31 else (x >> (8 * (31 - i))) & 0xFF


def w32(x): return u(x).to_bytes(32, "big")


# ------------------------------------------------------------------ BitMath.sol:14-50
def msb(x):
    if not x > 0: raise Revert("BitMath require")
    r = shl(7, lt(0xffffffffffffffffffffffffffffffff, x))
    r = r | shl(6, lt(0xffffffffffffffff, shr(r, x)))
    r = r | shl(5, lt(0xffffffff, shr(r, x)))
    r = r | shl(4, lt(0xffff, shr(r, x)))
    r = r | shl(3, lt(0xff, shr(r, x)))
    r = r | byte(0x1f & shr(shr(r, x), 0x8421084210842108cc6318c6db6d54be),
                 0x0706060506020500060203020504000106050205030304010505030400000000)
    return r & 0xFF


def lsb(x):
    if not x > 0: raise Revert("BitMath require")
    x = x & sub(0, x)
    r = shl(5, shr(252, shl(shl(2, shr(250, mul(x, 0xb6db6db6ddddddddd34d34d349249249210842108c6318c639ce739cffffffff))),
                            0x8040405543005266443200005020610674053026020000107506200176117077)))
    r = r | byte(div(0xd76453e0, shr(r, x)) & 0x1f,
                 0x001f0d1e100c1d070f090b19131c1706010e11080a1a141802121b1503160405)
    return r & 0xFF


# ------------------------------------------------------------------ FullMath.sol:13-110
def mulDiv(a, b, denominator):
    prod0 = mul(a, b)
    mm = mulmod(a, b, M)
    prod1 = sub(sub(mm, prod0), lt(mm, prod0))
    if not denominator > prod1: raise Revert("FullMath require")
    if prod1 == 0:
        return div(prod0, denominator)
    remainder = mulmod(a, b, denominator)
    prod1 = sub(prod1, gt(remainder, prod0))
    prod0 = sub(prod0, remainder)
    twos = sub(0, denominator) & denominator
    denominator = div(denominator, twos)
    prod0 = div(prod0, twos)
    twos = add(div(sub(0, twos), twos), 1)
    prod0 |= mul(prod1, twos)
    inv = mul(3, denominator) ^ 2
    for _ in range(6):
        inv = mul(inv, sub(2, mul(denominator, inv)))
    return mul(prod0, inv)


def mulDivRoundingUp(a, b, denominator):
    result = mulDiv(a, b, denominator)
    if mulmod(a, b, denominator) != 0:
        result = add(result, 1)
        if not result > 0: raise Revert("FullMath roundup require")
    return result


# ------------------------------------------------------------------ UnsafeMath.sol
def divRoundingUp(x, y): return add(div(x, y), gt(mod(x, y), 0))
def simpleMulDiv(a, b, d): return div(mul(a, b), d)


# ------------------------------------------------------------------ TickMath.sol
_tm = open(os.path.join(SRC, "libraries", "TickMath.sol")).read()
MIN_TICK = int(re.search(r"MIN_TICK = (-?\d+);", _tm).group(1))
MAX_TICK = int(re.search(r"MAX_TICK = (-?\d+);", _tm).group(1))
MIN_SQRT_PRICE = int(re.search(r"MIN_SQRT_PRICE = (\d+);", _tm).group(1))
MAX_SQRT_PRICE = int(re.search(r"MAX_SQRT_PRICE = (\d+);", _tm).group(1))
_FIRST = int(re.search(r"price := xor\(shl\(128, 1\), mul\(xor\(shl\(128, 1\), (0x[0-9a-f]+)\), and\(absTick, 0x1\)\)\)", _tm).group(1), 16)
_STEPS = [(int(a, 16), int(b, 16)) for a, b in
          re.findall(r"if \(absTick & (0x[0-9a-f]+) != 0\) price = \(price \* (0x[0-9a-f]+)\) >> 128;", _tm)]
assert len(_STEPS) == 19 and [a for a, _ in _STEPS] == [1 << i for i in range(1, 20)], _STEPS
_LOGMUL = int(re.search(r"log_sqrt10001 = log_2 \* (\d+);", _tm).group(1))
_LOW = int(re.search(r"tickLow = int24\(\(log_sqrt10001 - (\d+)\) >> 128\);", _tm).group(1))
_HI = int(re.search(r"tickHi = int24\(\(log_sqrt10001 \+ (\d+)\) >> 128\);", _tm).group(1))
_LOGBITS = [int(x) for x in re.findall(r"log_2 := or\(log_2, shl\((\d+), f\)\)", _tm)]
assert _LOGBITS == list(range(63, 49, -1)), _LOGBITS
# the last iteration in the source text has no "r := shr(f, r)"; count them to follow the text
_NSHIFT = len(re.findall(r"r := shr\(f, r\)", _tm))
assert _NSHIFT == 13
_minmax = int(re.search(r"MAX_SQRT_PRICE_MINUS_MIN_SQRT_PRICE_MINUS_ONE =\s*(\d+) - (\d+) - 1;", _tm).group(1))
assert _minmax == MAX_SQRT_PRICE


def getSqrtPriceAtTick(tick):  # TickMath.sol:60-118 ; tick is a python int
    t = signextend(2, u(tick))
    mask = sar(255, t)
    absTick = mask ^ add(mask, t)
    if absTick > MAX_TICK: raise Revert("InvalidTick")
    price = shl(128, 1) ^ mul(shl(128, 1) ^ _FIRST, absTick & 1)
    for bit, c in _STEPS:
        if absTick & bit != 0: price = mul(price, c) >> 128
    if sgt(t, 0): price = div(M, price)
    return shr(32, add(price, sub(shl(32, 1), 1))) & ((1 << 160) - 1)


def _int24(x):  # solidity int24(int256) truncation
    x &= 0xFFFFFF
    return x - (1 << 24) if x & 0x800000 else x


def getTickAtSqrtPrice(sqrtPriceX96):  # TickMath.sol:125-241
    if sub(sqrtPriceX96, MIN_SQRT_PRICE) > MAX_SQRT_PRICE - MIN_SQRT_PRICE - 1: raise Revert("InvalidSqrtPrice")
    price = shl(32, sqrtPriceX96)
    r = price
    m = msb(r)
    if m >= 128: r = shr(m - 127, price)
    else: r = shl(127 - m, price)
    log_2 = shl(64, u(m - 128))
    for i, bit in enumerate(_LOGBITS):
        r = shr(127, mul(r, r))
        f = shr(128, r)
        log_2 = log_2 | shl(bit, f)
        if i < _NSHIFT: r = shr(f, r)
    log_sqrt10001 = mul(log_2, _LOGMUL)
    tickLow = _int24(sar(128, sub(log_sqrt10001, _LOW)))
    tickHi = _int24(sar(128, add(log_sqrt10001, _HI)))
    if tickLow == tickHi: return tickLow
    return tickHi if getSqrtPriceAtTick(tickHi) <= sqrtPriceX96 else tickLow


# ------------------------------------------------------------------ SqrtPriceMath.sol
Q96 = 1 << 96
Q128 = 1 << 128
U160 = (1 << 160) - 1
U128 = (1 << 128) - 1


def _toUint160(x):
    if x > U160: raise Revert("SafeCastOverflow")
    return x


def nextFromAmount0RoundingUp(sqrtPX96, liquidity, amount, add_):  # SqrtPriceMath.sol:31-74
    if amount == 0: return sqrtPX96
    numerator1 = liquidity << 96
    if add_:
        product = mul(amount, sqrtPX96)
        if div(product, amount) == sqrtPX96:
            denominator = add(numerator1, product)
            if denominator >= numerator1:
                return mulDivRoundingUp(numerator1, sqrtPX96, denominator) & U160
        den = (numerator1 // sqrtPX96) + amount  # checked addition
        if den > M: raise Revert("panic overflow")
        return divRoundingUp(numerator1, den) & U160
    product = mul(amount, sqrtPX96)
    if not ((div(product, amount) == sqrtPX96) and numerator1 > product): raise Revert("PriceOverflow")
    denominator = sub(numerator1, product)
    return _toUint160(mulDivRoundingUp(numerator1, sqrtPX96, denominator))


def nextFromAmount1RoundingDown(sqrtPX96, liquidity, amount, add_):  # SqrtPriceMath.sol:86-120
    if add_:
        if amount <= U160:
            if liquidity == 0: raise Revert("panic div0")
            quotient = (amount << 96) // liquidity
        else:
            quotient = mulDiv(amount, Q96, liquidity)
        tot = sqrtPX96 + quotient
        if tot > M: raise Revert("panic overflow")
        return _toUint160(tot)
    if amount <= U160:
        quotient = divRoundingUp(amount << 96, liquidity)
    else:
        quotient = mulDivRoundingUp(amount, Q96, liquidity)
    if not sqrtPX96 > quotient: raise Revert("NotEnoughLiquidity")
    return (sqrtPX96 - quotient) & U160


def getNextSqrtPriceFromInput(sqrtPX96, liquidity, amountIn, zeroForOne):  # :129-149
    if sqrtPX96 == 0 or liquidity == 0: raise Revert("InvalidPriceOrLiquidity")
    return nextFromAmount0RoundingUp(sqrtPX96, liquidity, amountIn, True) if zeroForOne \
        else nextFromAmount1RoundingDown(sqrtPX96, liquidity, amountIn, True)


def getNextSqrtPriceFromOutput(sqrtPX96, liquidity, amountOut, zeroForOne):  # :158-178
    if sqrtPX96 == 0 or liquidity == 0: raise Revert("InvalidPriceOrLiquidity")
    return nextFromAmount1RoundingDown(sqrtPX96, liquidity, amountOut, False) if zeroForOne \
        else nextFromAmount0RoundingUp(sqrtPX96, liquidity, amountOut, False)


def getAmount0Delta(a, b, liquidity, roundUp):  # :188-211
    if a > b: a, b = b, a
    if a == 0: raise Revert("InvalidPrice")
    numerator1 = liquidity << 96
    numerator2 = b - a
    if roundUp:
        return divRoundingUp(mulDivRoundingUp(numerator1, numerator2, b), a)
    return mulDiv(numerator1, numerator2, b) // a


def absDiff(a, b):  # :214-225
    diff = sub(a & U160, b & U160)
    mask = sar(255, diff)
    return mask ^ add(mask, diff)


def getAmount1Delta(a, b, liquidity, roundUp):  # :234-254
    numerator = absDiff(a, b)
    amount1 = mulDiv(liquidity, numerator, Q96)
    return add(amount1, gt(mulmod(liquidity, numerator, Q96), 0) & (1 if roundUp else 0))


def _toInt256(x):
    if x >= T255: raise Revert("SafeCastOverflow")
    return x


def getAmount0DeltaSigned(a, b, liq):  # :261-271 ; liq python signed int128
    if liq < 0: return _toInt256(getAmount0Delta(a, b, (-liq) & U128, False))
    return -_toInt256(getAmount0Delta(a, b, liq & U128, True))


def getAmount1DeltaSigned(a, b, liq):  # :278-288
    if liq < 0: return _toInt256(getAmount1Delta(a, b, (-liq) & U128, False))
    return -_toInt256(getAmount1Delta(a, b, liq & U128, True))


# ------------------------------------------------------------------ SwapMath.sol
MAX_SWAP_FEE = 10 ** 6
STEP_CAP = 20000


def getSqrtPriceTarget(zeroForOne, nextP, limitP):  # SwapMath.sol:20-37
    nextP &= U160; limitP &= U160
    nextOrLimit = lt(nextP, limitP) ^ (1 if zeroForOne else 0)
    symDiff = nextP ^ limitP
    return limitP ^ mul(symDiff, nextOrLimit)


def computeSwapStep(cur, target, liquidity, amountRemaining, feePips):  # SwapMath.sol:51-107 ; amountRemaining signed
    zeroForOne = cur >= target
    exactIn = amountRemaining < 0
    if exactIn:
        absRem = u(-amountRemaining)
        lessFee = mulDiv(absRem, sub(MAX_SWAP_FEE, feePips), MAX_SWAP_FEE)
        amountIn = getAmount0Delta(target, cur, liquidity, True) if zeroForOne else getAmount1Delta(cur, target, liquidity, True)
        if lessFee >= amountIn:
            nxt = target
            feeAmount = amountIn if feePips == MAX_SWAP_FEE else mulDivRoundingUp(amountIn, feePips, sub(MAX_SWAP_FEE, feePips))
        else:
            amountIn = lessFee
            nxt = getNextSqrtPriceFromInput(cur, liquidity, lessFee, zeroForOne)
            feeAmount = sub(absRem, amountIn)
        amountOut = getAmount1Delta(nxt, cur, liquidity, False) if zeroForOne else getAmount0Delta(cur, nxt, liquidity, False)
    else:
        amountOut = getAmount1Delta(target, cur, liquidity, False) if zeroForOne else getAmount0Delta(cur, target, liquidity, False)
        if u(amountRemaining) >= amountOut:
            nxt = target
        else:
            amountOut = u(amountRemaining)
            nxt = getNextSqrtPriceFromOutput(cur, liquidity, amountOut, zeroForOne)
        amountIn = getAmount0Delta(nxt, cur, liquidity, True) if zeroForOne else getAmount1Delta(cur, nxt, liquidity, True)
        feeAmount = mulDivRoundingUp(amountIn, feePips, sub(MAX_SWAP_FEE, feePips))
    return nxt, amountIn, amountOut, feeAmount


# ------------------------------------------------------------------ LiquidityMath.sol:10-18
def addDelta(x, y):  # x uint128, y python signed
    z = add(x & U128, signextend(15, u(y)))
    if shr(128, z): raise Revert("SafeCastOverflow liquidity")
    return z


# ------------------------------------------------------------------ storage layout
POOLS_SLOT = 6           # Owned.owner 0, protocolFeesAccrued 1, protocolFeeController 2, isOperator 3, balanceOf 4, allowance 5, _pools 6
FEES_SLOT = 1
ISOP_SLOT = 3
BAL_SLOT = 4
ALLOW_SLOT = 5


def kslot(key32: bytes, slot: int): return int.from_bytes(keccak(key32 + w32(slot)), "big")
def pool_base(pool_id: bytes): return kslot(pool_id, POOLS_SLOT)
def tick_slot(base, tick): return kslot(w32(u(tick)), base + 4)
def bitmap_slot(base, wordPos): return kslot(w32(u(wordPos)), base + 5)
def position_slot(base, key: bytes): return kslot(key, base + 6)
def fees_slot(currency: int): return kslot(w32(currency), FEES_SLOT)
def bal_slot(owner: int, id_: int): return kslot(w32(id_), kslot(w32(owner), BAL_SLOT))
def isop_slot(owner: int, op: int): return kslot(w32(op), kslot(w32(owner), ISOP_SLOT))
def allow_slot(owner: int, spender: int, id_: int): return kslot(w32(id_), kslot(w32(spender), kslot(w32(owner), ALLOW_SLOT)))


def pool_id(c0: int, c1: int, fee: int, spacing: int, hooks: int) -> bytes:  # PoolId.sol:10-15, keccak of 5 words
    return keccak(w32(c0) + w32(c1) + w32(fee) + w32(u(spacing)) + w32(hooks))


def position_key(owner: int, tickLower: int, tickUpper: int, salt: bytes) -> bytes:  # Position.sol:44-61, 58 bytes packed
    return keccak(owner.to_bytes(20, "big") + (tickLower & 0xFFFFFF).to_bytes(3, "big") + (tickUpper & 0xFFFFFF).to_bytes(3, "big") + salt)


class Storage:
    """Words come from `pre` (proven words) or, in discovery mode, from a loader callback. Reads of a
    slot that is neither known nor loadable raise KeyError, so a strict run cannot use an unproven word."""
    def __init__(self, pre=None, loader=None):
        self.pre = dict(pre or {}); self.loader = loader
        self.cur = {}; self.reads = set(); self.writes = {}
    def load(self, slot):
        self.reads.add(slot)
        if slot in self.cur: return self.cur[slot]
        if slot not in self.pre:
            if self.loader is None: raise KeyError(f"slot {slot:#x} not proven")
            self.pre[slot] = self.loader(slot)
        return self.pre[slot]
    def store(self, slot, val):
        self.load(slot)  # an SSTORE in the trie model needs the pre word anyway; keeps the slot in the proof set
        self.cur[slot] = u(val); self.writes[slot] = u(val)


# ------------------------------------------------------------------ Slot0.sol
def s0_price(w): return w & U160
def s0_tick(w): return s(signextend(2, shr(160, w)))
def s0_protocolFee(w): return shr(184, w) & 0xFFFFFF
def s0_lpFee(w): return shr(208, w) & 0xFFFFFF
def s0_setPrice(w, p): return (w & (M ^ U160)) | (p & U160)
def s0_setTick(w, t): return (w & (M ^ shl(160, 0xFFFFFF))) | shl(160, u(t) & 0xFFFFFF)
def s0_setLpFee(w, f): return (w & (M ^ shl(208, 0xFFFFFF))) | shl(208, f & 0xFFFFFF)
def s0_setProtocolFee(w, f): return (w & (M ^ shl(184, 0xFFFFFF))) | shl(184, f & 0xFFFFFF)


# ------------------------------------------------------------------ TickBitmap.sol
def compress(tick, spacing):  # :19-34
    t = signextend(2, u(tick)); sp = signextend(2, u(spacing))
    return _int24(sub(sdiv(t, sp), slt(smod(t, sp), 0)))


def position(tick):  # :40-46
    return s(sar(8, signextend(2, u(tick)))), u(tick) & 0xFF


def flipTick(st, base, tick, spacing):  # :52-73
    t = signextend(2, u(tick)); sp = signextend(2, u(spacing))
    if smod(t, sp): raise Revert("TickMisaligned")
    t = sdiv(t, sp)
    slot = int.from_bytes(keccak(w32(sar(8, t)) + w32(base + 5)), "big")
    st.store(slot, st.load(slot) ^ shl(t & 0xff, 1))


def nextInitializedTickWithinOneWord(st, base, tick, spacing, lte):  # :83-121
    compressed = compress(tick, spacing)
    if lte:
        wordPos, bitPos = position(compressed)
        mask = M >> (255 - bitPos)
        masked = st.load(bitmap_slot(base, wordPos)) & mask
        initialized = masked != 0
        if initialized:
            nxt = _int24((compressed - ((bitPos - msb(masked)) & 0xFFFFFF)) * spacing)
        else:
            nxt = _int24((compressed - bitPos) * spacing)
    else:
        compressed = _int24(compressed + 1)
        wordPos, bitPos = position(compressed)
        mask = M ^ ((1 << bitPos) - 1)
        masked = st.load(bitmap_slot(base, wordPos)) & mask
        initialized = masked != 0
        if initialized:
            nxt = _int24((compressed + ((lsb(masked) - bitPos) & 0xFFFFFF)) * spacing)
        else:
            nxt = _int24((compressed + (255 - bitPos)) * spacing)
    return nxt, initialized


# ------------------------------------------------------------------ Pool.sol
def _toInt128(x):  # SafeCast.toInt128(int256) on python signed
    if not (-(1 << 127) <= x < (1 << 127)): raise Revert("SafeCastOverflow")
    return x


def _uToInt128(x):
    if x >= 1 << 127: raise Revert("SafeCastOverflow")
    return x


def crossTick(st, base, tick, fg0, fg1):  # Pool.sol:602-612
    ts = tick_slot(base, tick)
    st.store(ts + 1, sub(fg0, st.load(ts + 1)))
    st.store(ts + 2, sub(fg1, st.load(ts + 2)))
    return s(signextend(15, shr(128, st.load(ts))))


def calculateSwapFee(protocolFee, lpFee):  # ProtocolFeeLibrary.sol:36-43
    a = protocolFee & 0xfff; b = lpFee & 0xffffff
    return sub(add(a, b), div(mul(a, b), 10 ** 6)) & 0xFFFFFF


def pool_swap(st, base, amountSpecified, tickSpacing, zeroForOne, sqrtPriceLimitX96, lpFeeOverride=0):
    """Pool.sol:279-463. Returns (amount0, amount1, amountToProtocol, swapFee, price, tick, liquidity)."""
    slot0Start = st.load(base)
    pf = s0_protocolFee(slot0Start)
    protocolFee = (pf & 0xfff) if zeroForOne else (pf >> 12) & 0xFFFF
    remaining = amountSpecified
    calculated = 0
    price = s0_price(slot0Start)
    tick = s0_tick(slot0Start)
    liquidity = st.load(base + 3) & U128
    if lpFeeOverride & 0x400000:
        lpFee = lpFeeOverride & 0xBFFFFF
        if lpFee > 1000000: raise Revert("LPFeeTooLarge")
    else:
        lpFee = s0_lpFee(slot0Start)
    swapFee = lpFee if protocolFee == 0 else calculateSwapFee(protocolFee & 0xFFFF, lpFee)
    if swapFee >= MAX_SWAP_FEE and amountSpecified > 0: raise Revert("InvalidFeeForExactOut")
    if amountSpecified == 0: return 0, 0, 0, swapFee, price, tick, liquidity, 0
    if zeroForOne:
        if sqrtPriceLimitX96 >= price: raise Revert("PriceLimitAlreadyExceeded")
        if sqrtPriceLimitX96 <= MIN_SQRT_PRICE: raise Revert("PriceLimitOutOfBounds")
    else:
        if sqrtPriceLimitX96 <= price: raise Revert("PriceLimitAlreadyExceeded")
        if sqrtPriceLimitX96 >= MAX_SQRT_PRICE: raise Revert("PriceLimitOutOfBounds")
    fgSlot = base + 1 if zeroForOne else base + 2
    fg = st.load(fgSlot)
    toProtocol = 0
    steps = 0
    while not (remaining == 0 or price == sqrtPriceLimitX96):
        steps += 1
        if steps > STEP_CAP: raise Revert('step cap: the loop does not end (only reachable with a planted fault)')
        start = price
        tickNext, initialized = nextInitializedTickWithinOneWord(st, base, tick, tickSpacing, zeroForOne)
        if tickNext <= MIN_TICK: tickNext = MIN_TICK
        if tickNext >= MAX_TICK: tickNext = MAX_TICK
        priceNext = getSqrtPriceAtTick(tickNext)
        price, amountIn, amountOut, feeAmount = computeSwapStep(
            price, getSqrtPriceTarget(zeroForOne, priceNext, sqrtPriceLimitX96), liquidity, remaining, swapFee)
        if amountSpecified > 0:
            remaining = s(sub(u(remaining), _toInt256(amountOut)))
            calculated -= _toInt256(amountIn + feeAmount)
        else:
            remaining = s(add(u(remaining), _toInt256(amountIn + feeAmount)))
            calculated += _toInt256(amountOut)
        if not -(1 << 255) <= calculated < (1 << 255): raise Revert("panic")
        if protocolFee > 0:
            delta = feeAmount if swapFee == protocolFee else div(mul(add(amountIn, feeAmount), protocolFee), 10 ** 6)
            feeAmount = sub(feeAmount, delta)
            toProtocol = add(toProtocol, delta)
        if liquidity > 0:
            fg = add(fg, simpleMulDiv(feeAmount, Q128, liquidity))
        if price == priceNext:
            if initialized:
                if zeroForOne: g0, g1 = fg, st.load(base + 2)
                else: g0, g1 = st.load(base + 1), fg
                net = crossTick(st, base, tickNext, g0, g1)
                if zeroForOne: net = -net
                liquidity = addDelta(liquidity, net)
            tick = _int24(tickNext - 1) if zeroForOne else tickNext
        elif price != start:
            tick = getTickAtSqrtPrice(price)
    st.store(base, s0_setPrice(s0_setTick(slot0Start, tick), price))
    if (st.load(base + 3) & U128) != liquidity:
        st.store(base + 3, (st.load(base + 3) & (M ^ U128)) | liquidity)
    st.store(fgSlot, fg)
    spec = s(sub(u(amountSpecified), u(remaining)))
    if zeroForOne != (amountSpecified < 0):
        a0, a1 = _toInt128(calculated), _toInt128(spec)
    else:
        a0, a1 = _toInt128(spec), _toInt128(calculated)
    return a0, a1, toProtocol, swapFee, price, tick, liquidity, steps


def tickSpacingToMaxLiquidityPerTick(spacing):  # Pool.sol:565-582
    sp = signextend(2, u(spacing))
    minTick = sub(sdiv(u(MIN_TICK), sp), slt(smod(u(MIN_TICK), sp), 0))
    maxTick = sdiv(u(MAX_TICK), sp)
    numTicks = add(sub(maxTick, minTick), 1)
    return div(sub(shl(128, 1), 1), numTicks)


def updateTick(st, base, tick, liquidityDelta, upper):  # Pool.sol:520-558
    ts = tick_slot(base, tick)
    w = st.load(ts)
    grossBefore = w & U128
    netBefore = s(signextend(15, shr(128, w)))
    grossAfter = addDelta(grossBefore, liquidityDelta)
    flipped = (grossAfter == 0) != (grossBefore == 0)
    if grossBefore == 0:
        if tick <= s0_tick(st.load(base)):
            st.store(ts + 1, st.load(base + 1))
            st.store(ts + 2, st.load(base + 2))
    net = netBefore - liquidityDelta if upper else netBefore + liquidityDelta
    if not (-(1 << 127) <= net < (1 << 127)): raise Revert("panic int128")
    st.store(ts, (grossAfter & U128) | shl(128, u(net)))
    return flipped, grossAfter


def getFeeGrowthInside(st, base, tickLower, tickUpper):  # Pool.sol:488-511
    lo = tick_slot(base, tickLower); up = tick_slot(base, tickUpper)
    cur = s0_tick(st.load(base))
    if cur < tickLower:
        return sub(st.load(lo + 1), st.load(up + 1)), sub(st.load(lo + 2), st.load(up + 2))
    if cur >= tickUpper:
        return sub(st.load(up + 1), st.load(lo + 1)), sub(st.load(up + 2), st.load(lo + 2))
    return (sub(sub(st.load(base + 1), st.load(lo + 1)), st.load(up + 1)),
            sub(sub(st.load(base + 2), st.load(lo + 2)), st.load(up + 2)))


def pool_modifyLiquidity(st, base, owner, tickLower, tickUpper, liquidityDelta, tickSpacing, salt: bytes):
    """Pool.sol:146-238. Returns (delta0, delta1, fees0, fees1) as python signed ints."""
    if tickLower >= tickUpper: raise Revert("TicksMisordered")
    if tickLower < MIN_TICK: raise Revert("TickLowerOutOfBounds")
    if tickUpper > MAX_TICK: raise Revert("TickUpperOutOfBounds")
    flippedLower = flippedUpper = False
    if liquidityDelta != 0:
        flippedLower, gl = updateTick(st, base, tickLower, liquidityDelta, False)
        flippedUpper, gu = updateTick(st, base, tickUpper, liquidityDelta, True)
        if liquidityDelta >= 0:
            mx = tickSpacingToMaxLiquidityPerTick(tickSpacing)
            if gl > mx or gu > mx: raise Revert("TickLiquidityOverflow")
        if flippedLower: flipTick(st, base, tickLower, tickSpacing)
        if flippedUpper: flipTick(st, base, tickUpper, tickSpacing)
    fgi0, fgi1 = getFeeGrowthInside(st, base, tickLower, tickUpper)
    ps = position_slot(base, position_key(owner, tickLower, tickUpper, salt))
    pw = st.load(ps)
    liq = pw & U128
    if liquidityDelta == 0:
        if liq == 0: raise Revert("CannotUpdateEmptyPosition")
    else:
        st.store(ps, (pw & (M ^ U128)) | addDelta(liq, liquidityDelta))
    fees0 = mulDiv(sub(fgi0, st.load(ps + 1)), liq, Q128)
    fees1 = mulDiv(sub(fgi1, st.load(ps + 2)), liq, Q128)
    st.store(ps + 1, fgi0)
    st.store(ps + 2, fgi1)
    f0, f1 = _uToInt128(fees0), _uToInt128(fees1)
    if liquidityDelta < 0:
        for fl, t in ((flippedLower, tickLower), (flippedUpper, tickUpper)):
            if fl:
                ts = tick_slot(base, t)
                st.store(ts, 0); st.store(ts + 1, 0); st.store(ts + 2, 0)
    d0 = d1 = 0
    if liquidityDelta != 0:
        w = st.load(base)
        tick, price = s0_tick(w), s0_price(w)
        if tick < tickLower:
            d0 = _toInt128(getAmount0DeltaSigned(getSqrtPriceAtTick(tickLower), getSqrtPriceAtTick(tickUpper), liquidityDelta))
        elif tick < tickUpper:
            d0 = _toInt128(getAmount0DeltaSigned(price, getSqrtPriceAtTick(tickUpper), liquidityDelta))
            d1 = _toInt128(getAmount1DeltaSigned(getSqrtPriceAtTick(tickLower), price, liquidityDelta))
            lw = st.load(base + 3)
            st.store(base + 3, (lw & (M ^ U128)) | addDelta(lw & U128, liquidityDelta))
        else:
            d1 = _toInt128(getAmount1DeltaSigned(getSqrtPriceAtTick(tickLower), getSqrtPriceAtTick(tickUpper), liquidityDelta))
    return d0, d1, f0, f1


def pool_donate(st, base, amount0, amount1):  # Pool.sol:466-480
    liquidity = st.load(base + 3) & U128
    if liquidity == 0: raise Revert("NoLiquidityToReceiveFees")
    _uToInt128(amount0); _uToInt128(amount1)
    if amount0 > 0: st.store(base + 1, add(st.load(base + 1), simpleMulDiv(amount0, Q128, liquidity)))
    if amount1 > 0: st.store(base + 2, add(st.load(base + 2), simpleMulDiv(amount1, Q128, liquidity)))


def pool_initialize(st, base, sqrtPriceX96, lpFee):  # Pool.sol:100-107
    if s0_price(st.load(base)) != 0: raise Revert("PoolAlreadyInitialized")
    tick = getTickAtSqrtPrice(sqrtPriceX96)
    st.store(base, s0_setLpFee(s0_setTick(s0_setPrice(0, sqrtPriceX96), tick), lpFee))
    return tick


# ------------------------------------------------------------------ claims (ERC6909.sol:26-88, ERC6909Claims.sol:14-23)
def _checked_sub(a, b):
    if b > a: raise Revert("panic underflow")
    return a - b
def _checked_add(a, b):
    if a + b > M: raise Revert("panic overflow")
    return a + b


def claims_mint(st, to, id_, amount):
    sl = bal_slot(to, id_ & ((1 << 160) - 1)); st.store(sl, _checked_add(st.load(sl), amount))


def _spend(st, owner, spender, id_, amount):
    if owner != spender and not (st.load(isop_slot(owner, spender)) & 0xFF):
        asl = allow_slot(owner, spender, id_)
        al = st.load(asl)
        if al != M: st.store(asl, _checked_sub(al, amount))


def claims_burn(st, sender, from_, id_, amount):
    id_ &= (1 << 160) - 1  # CurrencyLibrary.fromId then toId keeps the low 160 bits
    _spend(st, from_, sender, id_, amount)
    sl = bal_slot(from_, id_); st.store(sl, _checked_sub(st.load(sl), amount))


def claims_transfer(st, sender, from_, to, id_, amount, via_from):
    if via_from: _spend(st, from_, sender, id_, amount)
    sl = bal_slot(from_, id_); st.store(sl, _checked_sub(st.load(sl), amount))
    sl = bal_slot(to, id_); st.store(sl, _checked_add(st.load(sl), amount))


if __name__ == "__main__":
    # self checks against plain integer arithmetic; these test the transcription, not any network
    import random
    rnd = random.Random(20261130)
    for _ in range(20000):
        a = rnd.getrandbits(rnd.choice([64, 128, 200, 256])); b = rnd.getrandbits(rnd.choice([64, 128, 200, 256]))
        d = rnd.getrandbits(rnd.choice([64, 128, 200, 256])) or 1
        if a * b // d <= M:
            assert mulDiv(a, b, d) == a * b // d
            if -(-a * b // d) <= M: assert mulDivRoundingUp(a, b, d) == -(-a * b // d)
    for _ in range(20000):
        x = rnd.getrandbits(rnd.randrange(1, 257)) or 1
        assert msb(x) == x.bit_length() - 1 and lsb(x) == (x & -x).bit_length() - 1
    assert getSqrtPriceAtTick(MIN_TICK) == MIN_SQRT_PRICE and getSqrtPriceAtTick(MAX_TICK) == MAX_SQRT_PRICE
    assert getSqrtPriceAtTick(0) == 1 << 96
    for _ in range(4000):
        t = rnd.randrange(MIN_TICK, MAX_TICK)
        p = getSqrtPriceAtTick(t)
        assert getTickAtSqrtPrice(p) == t and (t == MIN_TICK or getTickAtSqrtPrice(p - 1) == t - 1)
        assert getSqrtPriceAtTick(t + 1) > p
    print("model self checks OK")
