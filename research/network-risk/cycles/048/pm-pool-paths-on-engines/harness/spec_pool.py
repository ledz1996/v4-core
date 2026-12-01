"""cycle 048 / pm-pool-paths-on-engines: exact-integer reference for the pool-state paths of src/.

Every quantity is a Python integer; nothing here runs on an EVM. The definitions follow the NatSpec and text of
src/libraries/{TickMath,SqrtPriceMath,SwapMath,FullMath,TickBitmap,Position,Pool}.sol and src/PoolManager.sol:
  - mulDiv(a,b,d) = floor(a*b/d), reverting when d == 0 or the result >= 2^256 (FullMath NatSpec)
  - mulDivRoundingUp = ceil(a*b/d) under the same conditions
  - getTickAtSqrtPrice(p) = greatest tick t with getSqrtPriceAtTick(t) <= p (TickMath NatSpec), by bisection
  - getSqrtPriceAtTick: the bit-product of TickMath.sol:72-112 written out in integers (it is the specification of
    the table; its error against sqrt(1.0001^t)*2^96 was checked by cycle 45 math-diff spec_tickmath.py)
  - everything else is a transcription of the Solidity control flow with explicit range checks where Solidity has
    checked arithmetic or SafeCast.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from keccak import keccak256

U = 1 << 256
MIN_TICK, MAX_TICK = -887272, 887272
MIN_SQRT, MAX_SQRT = 4295128739, 1461446703485210103287273052203988822378723970342
Q96, Q128 = 1 << 96, 1 << 128


class Revert(Exception):
    pass


def req(c, what="revert"):
    if not c:
        raise Revert(what)


# ------------------------------------------------------------------ FullMath / UnsafeMath
def mulDiv(a, b, d):
    req(d != 0, "mulDiv d=0")
    q = a * b // d
    req(q < U, "mulDiv overflow")
    return q


def mulDivUp(a, b, d):
    req(d != 0, "mulDivUp d=0")
    q = -((-(a * b)) // d)
    req(q < U, "mulDivUp overflow")
    return q


def divUp(x, y):
    return 0 if y == 0 else x // y + (1 if x % y else 0)


# ------------------------------------------------------------------ TickMath
C = [0xfff97272373d413259a46990580e213a, 0xfff2e50f5f656932ef12357cf3c7fdcc, 0xffe5caca7e10e4e61c3624eaa0941cd0,
     0xffcb9843d60f6159c9db58835c926644, 0xff973b41fa98c081472e6896dfb254c0, 0xff2ea16466c96a3843ec78b326b52861,
     0xfe5dee046a99a2a811c461f1969c3053, 0xfcbe86c7900a88aedcffc83b479aa3a4, 0xf987a7253ac413176f2b074cf7815e54,
     0xf3392b0822b70005940c7a398e4b70f3, 0xe7159475a2c29b7443b29c7fa6e889d9, 0xd097f3bdfd2022b8845ad8f792aa5825,
     0xa9f746462d870fdf8a65dc1f90e061e5, 0x70d869a156d2a1b890bb3df62baf32f7, 0x31be135f97d08fd981231505542fcfa6,
     0x9aa508b5b7a84e1c677de54f3e99bc9, 0x5d6af8dedb81196699c329225ee604, 0x2216e584f5fa1ea926041bedfe98,
     0x48a170391f7dc42444e8fa2]
_SPAT = {}


def sqrtAtTick(t):
    if t in _SPAT:
        return _SPAT[t]
    a = abs(t)
    req(a <= MAX_TICK, "InvalidTick")
    price = 0xfffcb933bd6fad37aa2d162d1a594001 if a & 1 else 1 << 128
    for i, c in enumerate(C):
        if a & (2 << i):
            price = (price * c) >> 128
    if t > 0:
        price = (U - 1) // price  # TickMath.sol:104
    r = (price + (1 << 32) - 1) >> 32
    _SPAT[t] = r
    return r


def tickAtSqrt(p):
    req(MIN_SQRT <= p < MAX_SQRT, "InvalidSqrtPrice")
    lo, hi = MIN_TICK, MAX_TICK
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if sqrtAtTick(mid) <= p:
            lo = mid
        else:
            hi = mid - 1
    return lo


# ------------------------------------------------------------------ SqrtPriceMath
def nextFromAmount0(sp, L, amt, add):
    if amt == 0:
        return sp
    n1 = L << 96
    if add:
        product = amt * sp
        if product < U:
            den = n1 + product
            if den < U:
                return mulDivUp(n1, sp, den)
        return divUp(n1, n1 // sp + amt)  # denominator checked for overflow
    product = amt * sp
    req(product < U and n1 > product, "PriceOverflow")
    r = mulDivUp(n1, sp, n1 - product)
    req(r < (1 << 160), "toUint160")
    return r


def nextFromAmount1(sp, L, amt, add):
    if add:
        q = ((amt << 96) // L) if amt < (1 << 160) else mulDiv(amt, Q96, L)
        r = sp + q
        req(r < (1 << 160), "toUint160")
        return r
    q = divUp(amt << 96, L) if amt < (1 << 160) else mulDivUp(amt, Q96, L)
    req(sp > q, "NotEnoughLiquidity")
    return sp - q


def nextFromInput(sp, L, a, zfo):
    req(sp > 0 and L > 0, "InvalidPriceOrLiquidity")
    return nextFromAmount0(sp, L, a, True) if zfo else nextFromAmount1(sp, L, a, True)


def nextFromOutput(sp, L, a, zfo):
    req(sp > 0 and L > 0, "InvalidPriceOrLiquidity")
    return nextFromAmount1(sp, L, a, False) if zfo else nextFromAmount0(sp, L, a, False)


def amount0(a, b, L, up):
    if a > b:
        a, b = b, a
    req(a > 0, "InvalidPrice")
    n1, n2 = L << 96, b - a
    return divUp(mulDivUp(n1, n2, b), a) if up else mulDiv(n1, n2, b) // a


def amount1(a, b, L, up):
    d = abs(a - b)
    r = mulDiv(L, d, Q96)
    if up and (L * d) % Q96:
        r += 1
    return r


def toInt256(x):
    req(x < (1 << 255), "SafeCastOverflow")
    return x


def amount0Signed(a, b, L):
    return toInt256(amount0(a, b, -L, False)) if L < 0 else -toInt256(amount0(a, b, L, True))


def amount1Signed(a, b, L):
    return toInt256(amount1(a, b, -L, False)) if L < 0 else -toInt256(amount1(a, b, L, True))


# ------------------------------------------------------------------ SwapMath
def priceTarget(zfo, nxt, lim):
    return max(nxt, lim) if zfo else min(nxt, lim)


def swapStep(cur, tgt, L, rem, fee):
    zfo = cur >= tgt
    if rem < 0:
        less = mulDiv(-rem, 10 ** 6 - fee, 10 ** 6)
        ain = amount0(tgt, cur, L, True) if zfo else amount1(cur, tgt, L, True)
        if less >= ain:
            nxt = tgt
            feeAmt = ain if fee == 10 ** 6 else mulDivUp(ain, fee, 10 ** 6 - fee)
        else:
            ain = less
            nxt = nextFromInput(cur, L, less, zfo)
            feeAmt = -rem - ain
        aout = amount1(nxt, cur, L, False) if zfo else amount0(cur, nxt, L, False)
    else:
        aout = amount1(tgt, cur, L, False) if zfo else amount0(cur, tgt, L, False)
        if rem >= aout:
            nxt = tgt
        else:
            aout = rem
            nxt = nextFromOutput(cur, L, aout, zfo)
        ain = amount0(nxt, cur, L, True) if zfo else amount1(cur, nxt, L, True)
        feeAmt = mulDivUp(ain, fee, 10 ** 6 - fee)
    return nxt, ain, aout, feeAmt


# ------------------------------------------------------------------ helpers for signed fixed-width values
def i128(x):
    req(-(1 << 127) <= x < (1 << 127), "SafeCastOverflow int128")
    return x


def u256(x):
    return x % U


def addDelta(x, y):
    r = x + y
    req(0 <= r < (1 << 128), "LiquidityMath")
    return r


def maxLiqPerTick(ts):
    def sdiv(a, b):
        q = abs(a) // abs(b)
        return q if (a >= 0) == (b >= 0) else -q

    def smod(a, b):
        r = abs(a) % abs(b)
        return r if a >= 0 else -r
    mn = sdiv(MIN_TICK, ts) - (1 if smod(MIN_TICK, ts) < 0 else 0)
    mx = sdiv(MAX_TICK, ts)
    return ((1 << 128) - 1) // (mx - mn + 1)


# ------------------------------------------------------------------ TickBitmap
def compress(t, ts):
    q = abs(t) // ts
    q = q if t >= 0 else -q  # sdiv truncates toward zero
    r = abs(t) % ts
    return q - (1 if (t < 0 and r != 0) else 0)


def bpos(c):
    return c >> 8, c & 0xff  # arithmetic shift for negative python ints matches SAR


def nextInit(bm, tick, ts, lte):
    c = compress(tick, ts)
    if lte:
        w, b = bpos(c)
        mask = (U - 1) >> (255 - b)
        masked = bm.get(w, 0) & mask
        init = masked != 0
        nxt = (c - (b - (masked.bit_length() - 1))) * ts if init else (c - b) * ts
    else:
        c += 1
        w, b = bpos(c)
        mask = (U - 1) ^ ((1 << b) - 1)
        masked = bm.get(w, 0) & mask
        init = masked != 0
        lsb = (masked & -masked).bit_length() - 1
        nxt = (c + (lsb - b)) * ts if init else (c + (255 - b)) * ts
    return nxt, init


def flip(bm, t, ts):
    req(t % ts == 0 if t >= 0 else (-t) % ts == 0, "TickMisaligned")
    c = t // ts if t >= 0 else -((-t) // ts)
    w, b = bpos(c)
    bm[w] = bm.get(w, 0) ^ (1 << b)


# ------------------------------------------------------------------ pool
class Pool:
    def __init__(self, c0, c1, fee, ts):
        self.c0, self.c1, self.fee, self.ts = c0, c1, fee, ts
        self.sp = 0
        self.tick = 0
        self.pfee = 0
        self.lpfee = 0
        self.fg0 = self.fg1 = 0
        self.L = 0
        self.ticks = {}  # t -> [gross, net, fgo0, fgo1]
        self.bm = {}
        self.pos = {}  # key -> [liq, fgi0, fgi1]

    def initialize(self, sp):
        req(self.sp == 0, "PoolAlreadyInitialized")
        self.tick = tickAtSqrt(sp)
        self.sp, self.lpfee, self.pfee = sp, self.fee, 0
        return self.tick

    def slot0(self):
        return (self.sp | ((self.tick & 0xffffff) << 160) | (self.pfee << 184) | (self.lpfee << 208)) % U

    def updateTick(self, t, dL, upper):
        info = self.ticks.get(t, [0, 0, 0, 0])
        gb, nb = info[0], info[1]
        ga = addDelta(gb, dL)
        flipped = (ga == 0) != (gb == 0)
        if gb == 0 and t <= self.tick:
            info[2], info[3] = self.fg0, self.fg1
        net = nb - dL if upper else nb + dL
        req(-(1 << 127) <= net < (1 << 127), "int128 overflow")
        info[0], info[1] = ga, net
        self.ticks[t] = info
        return flipped, ga

    def fgInside(self, lo, up):
        L_ = self.ticks.get(lo, [0, 0, 0, 0])
        Up = self.ticks.get(up, [0, 0, 0, 0])
        if self.tick < lo:
            return u256(L_[2] - Up[2]), u256(L_[3] - Up[3])
        if self.tick >= up:  # Pool.sol:501
            return u256(Up[2] - L_[2]), u256(Up[3] - L_[3])
        return u256(self.fg0 - L_[2] - Up[2]), u256(self.fg1 - L_[3] - Up[3])

    def modify(self, owner, lo, up, dL, salt):
        req(lo < up and lo >= MIN_TICK and up <= MAX_TICK, "ticks")
        fl = fu = False
        if dL != 0:
            fl, gl = self.updateTick(lo, dL, False)
            fu, gu = self.updateTick(up, dL, True)
            if dL >= 0:
                m = maxLiqPerTick(self.ts)
                req(gl <= m and gu <= m, "TickLiquidityOverflow")
            if fl:
                flip(self.bm, lo, self.ts)
            if fu:
                flip(self.bm, up, self.ts)
        f0, f1 = self.fgInside(lo, up)
        k = posKey(owner, lo, up, salt)
        p = self.pos.setdefault(k, [0, 0, 0])
        liq = p[0]
        if dL == 0:
            req(liq != 0, "CannotUpdateEmptyPosition")
        else:
            p[0] = addDelta(liq, dL)
        o0 = mulDiv(u256(f0 - p[1]), liq, Q128)
        o1 = mulDiv(u256(f1 - p[2]), liq, Q128)
        p[1], p[2] = f0, f1
        fee = (i128(o0), i128(o1))
        if dL < 0:
            if fl:
                del self.ticks[lo]
            if fu:
                del self.ticks[up]
        d = (0, 0)
        if dL != 0:
            if self.tick < lo:
                d = (i128(amount0Signed(sqrtAtTick(lo), sqrtAtTick(up), dL)), 0)
            elif self.tick < up:
                d = (i128(amount0Signed(self.sp, sqrtAtTick(up), dL)), i128(amount1Signed(sqrtAtTick(lo), self.sp, dL)))
                self.L = addDelta(self.L, dL)
            else:
                d = (0, i128(amount1Signed(sqrtAtTick(lo), sqrtAtTick(up), dL)))
        return d, fee

    def swap(self, zfo, amt, lim):
        pf = (self.pfee & 0xfff) if zfo else (self.pfee >> 12)
        swapFee = self.lpfee if pf == 0 else pf + self.lpfee - pf * self.lpfee // 10 ** 6
        if swapFee >= 10 ** 6:
            req(not amt > 0, "InvalidFeeForExactOut")
        if amt == 0:
            return (0, 0), 0, swapFee
        if zfo:
            req(lim < self.sp, "PriceLimitAlreadyExceeded")
            req(lim > MIN_SQRT, "PriceLimitOutOfBounds")
        else:
            req(lim > self.sp, "PriceLimitAlreadyExceeded")
            req(lim < MAX_SQRT, "PriceLimitOutOfBounds")
        rem, calc = amt, 0
        sp, tick, L = self.sp, self.tick, self.L
        fgg = self.fg0 if zfo else self.fg1
        toProto = 0
        steps = []
        while not (rem == 0 or sp == lim):
            start = sp
            nxt, init = nextInit(self.bm, tick, self.ts, zfo)
            nxt = max(MIN_TICK, min(MAX_TICK, nxt))
            spn = sqrtAtTick(nxt)
            sp, ain, aout, fa = swapStep(sp, priceTarget(zfo, spn, lim), L, rem, swapFee)
            if amt > 0:
                rem -= aout
                calc -= ain + fa
            else:
                rem += ain + fa
                calc += aout
            if pf > 0:
                dlt = fa if swapFee == pf else (ain + fa) * pf // 10 ** 6
                fa -= dlt
                toProto += dlt
            if L > 0:
                fgg = u256(fgg + (fa * Q128 % U) // L)
            steps.append((nxt, init, sp, ain, aout, fa))
            if sp == spn:
                if init:
                    g0, g1 = (fgg, self.fg1) if zfo else (self.fg0, fgg)
                    info = self.ticks[nxt]
                    info[2], info[3] = u256(g0 - info[2]), u256(g1 - info[3])
                    net = -info[1] if zfo else info[1]
                    L = addDelta(L, net)
                tick = nxt - 1 if zfo else nxt
            elif sp != start:
                tick = tickAtSqrt(sp)
        self.sp, self.tick, self.L = sp, tick, L
        if zfo:
            self.fg0 = fgg
        else:
            self.fg1 = fgg
        if zfo != (amt < 0):
            d = (i128(calc), i128(amt - rem))
        else:
            d = (i128(amt - rem), i128(calc))
        self.lastSteps = steps
        return d, toProto, swapFee

    def donate(self, a0, a1):
        req(self.L != 0, "NoLiquidityToReceiveFees")
        d = (-i128(a0), -i128(a1))
        if a0 > 0:
            self.fg0 = u256(self.fg0 + (a0 * Q128 % U) // self.L)
        if a1 > 0:
            self.fg1 = u256(self.fg1 + (a1 * Q128 % U) // self.L)
        return d


def posKey(owner, lo, up, salt):
    return keccak256(owner.to_bytes(20, "big") + (lo & 0xffffff).to_bytes(3, "big") + (up & 0xffffff).to_bytes(3, "big")
                     + salt.to_bytes(32, "big"))


def w32(x):
    return (x % U).to_bytes(32, "big")


def mapSlot(key, slot):
    return int.from_bytes(keccak256(w32(key) + w32(slot)), "big")


def poolId(c0, c1, fee, ts, hooks=0):
    return int.from_bytes(keccak256(w32(c0) + w32(c1) + w32(fee) + w32(ts) + w32(hooks)), "big")
