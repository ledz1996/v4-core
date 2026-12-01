"""Route A of cycle 41 unit theme-canary-values-and-symbolic-bounds: integer formulas written fresh from src/ lines.
No code shared with tools/opdiff (pyevm.py, v4math.py), the Go model, or forge. Ideal integer arithmetic (floor, ceil)
is used wherever a source line says what it computes; the tick for a price is found by bisection on getSqrtPriceAtTick
(the definition in TickMath's natspec), not by the log2 method of TickMath.getTickAtSqrtPrice.
Usage: python3 routeA.py <out.json> [PLANT]   PLANT=1 plants a wrong constant (Q128 off by one) for the harness."""
import sys, json

PLANT = int(sys.argv[2]) if len(sys.argv) > 2 else 0
Q96 = 1 << 96
Q128 = (1 << 128) + (1 if PLANT == 1 else 0)
U256 = 1 << 256
MIN_TICK, MAX_TICK = -887272, 887272
MIN_P, MAX_P = 4295128739, 1461446703485210103287273052203988822378723970342  # TickMath.sol:31-32 (as printed)
SPACING = 32767
MAGIC = [0xfffcb933bd6fad37aa2d162d1a594001, 0xfff97272373d413259a46990580e213a, 0xfff2e50f5f656932ef12357cf3c7fdcc,
         0xffe5caca7e10e4e61c3624eaa0941cd0, 0xffcb9843d60f6159c9db58835c926644, 0xff973b41fa98c081472e6896dfb254c0,
         0xff2ea16466c96a3843ec78b326b52861, 0xfe5dee046a99a2a811c461f1969c3053, 0xfcbe86c7900a88aedcffc83b479aa3a4,
         0xf987a7253ac413176f2b074cf7815e54, 0xf3392b0822b70005940c7a398e4b70f3, 0xe7159475a2c29b7443b29c7fa6e889d9,
         0xd097f3bdfd2022b8845ad8f792aa5825, 0xa9f746462d870fdf8a65dc1f90e061e5, 0x70d869a156d2a1b890bb3df62baf32f7,
         0x31be135f97d08fd981231505542fcfa6, 0x9aa508b5b7a84e1c677de54f3e99bc9, 0x5d6af8dedb81196699c329225ee604,
         0x2216e584f5fa1ea926041bedfe98, 0x48a170391f7dc42444e8fa2]


class Revert(Exception):
    pass


def cdiv(a, b): return -(-a // b)


def sqrt_at(t):  # TickMath.sol getSqrtPriceAtTick
    a = abs(t)
    if a > MAX_TICK: raise Revert('InvalidTick')
    r = MAGIC[0] if a & 1 else 1 << 128
    for i in range(1, 20):
        if a >> i & 1: r = (r * MAGIC[i]) >> 128
    if t > 0: r = (U256 - 1) // r
    return cdiv(r, 1 << 32)


def tick_at(p):  # greatest tick with sqrt_at(tick) <= p, by bisection
    if not (MIN_P <= p < MAX_P): raise Revert('InvalidSqrtPrice')
    lo, hi = MIN_TICK, MAX_TICK
    while lo < hi:
        m = (lo + hi + 1) // 2
        if sqrt_at(m) <= p: lo = m
        else: hi = m - 1
    return lo


def amt0(a, b, L, up):  # SqrtPriceMath.sol:188-211, two roundings as written (inner mulDiv, outer div)
    a, b = min(a, b), max(a, b)
    n1 = L << 96
    if up: return cdiv(cdiv(n1 * (b - a), b), a)
    return (n1 * (b - a) // b) // a


def amt1(a, b, L, up):  # SqrtPriceMath.sol:234-254
    d = abs(a - b)
    return cdiv(L * d, Q96) if up else L * d // Q96


def next_in(p, L, amt, zfo):  # SqrtPriceMath.sol getNextSqrtPriceFromInput
    if p == 0 or L == 0: raise Revert('InvalidPriceOrLiquidity')
    if zfo:
        if amt == 0: return p
        n1 = L << 96
        return cdiv(n1 * p, n1 + amt * p)  # both branches of :29-42 compute ceil(n1 p / (n1 + amt p))
    q = (amt << 96) // L
    r = p + q
    if r >= 1 << 160: raise Revert('SafeCastOverflow')
    return r


def next_out(p, L, amt, zfo):
    if p == 0 or L == 0: raise Revert('InvalidPriceOrLiquidity')
    if zfo:  # amount1 out, rounding down: quotient rounded up
        q = cdiv(amt << 96, L)
        if p <= q: raise Revert('NotEnoughLiquidity')
        return p - q
    if amt == 0: return p
    n1 = L << 96
    if n1 <= amt * p: raise Revert('PriceOverflow')
    r = cdiv(n1 * p, n1 - amt * p)
    if r >= 1 << 160: raise Revert('SafeCastOverflow')
    return r


def step(cur, tgt, L, rem, fee, word=None):  # SwapMath.sol:51-107; word replaces the result read at :67-68 when given
    zfo = cur >= tgt
    if rem < 0:
        less = (-rem) * (10**6 - fee) // 10**6
        ain = amt0(tgt, cur, L, True) if zfo else amt1(cur, tgt, L, True)
        if word is not None: ain = word
        if less >= ain:
            nxt = tgt
            f = ain if fee == 10**6 else cdiv(ain * fee, 10**6 - fee)
        else:
            ain = less
            nxt = next_in(cur, L, less, zfo)
            f = (-rem) - ain
        aout = amt1(nxt, cur, L, False) if zfo else amt0(cur, nxt, L, False)
    else:
        aout = amt1(tgt, cur, L, False) if zfo else amt0(cur, tgt, L, False)
        if rem >= aout:
            nxt = tgt
        else:
            aout = rem
            nxt = next_out(cur, L, aout, zfo)
        ain = amt0(nxt, cur, L, True) if zfo else amt1(cur, nxt, L, True)
        f = cdiv(ain * fee, 10**6 - fee)
    return nxt, ain, aout, f


class Pool:
    def __init__(s, fee):
        s.fee = fee; s.ticks = {}; s.fg = [0, 0]; s.L = 0

    def initialize(s, p):
        s.p = p; s.tick = tick_at(p); return s.tick

    def next_tick(s, tick, lte):  # TickBitmap.sol:85-121, compressed ticks, words of 256
        c = tick // SPACING  # floor division equals compress() at :16-29
        init = sorted(t // SPACING for t in s.ticks)
        if lte:
            word_lo = (c >> 8) << 8
            cand = [x for x in init if word_lo <= x <= c]
            return (max(cand) * SPACING, True) if cand else (word_lo * SPACING, False)
        c += 1
        word_hi = ((c >> 8) << 8) + 255
        cand = [x for x in init if c <= x <= word_hi]
        return (min(cand) * SPACING, True) if cand else (word_hi * SPACING, False)

    def modify(s, lo, hi, L):
        for t, net in ((lo, L), (hi, -L)):
            s.ticks[t] = s.ticks.get(t, 0) + net
        if s.tick < lo:
            return (-amt0(sqrt_at(lo), sqrt_at(hi), L, True), 0)
        raise NotImplementedError

    def swap(s, zfo, spec, limit, word_at=None):
        rem, calc = spec, 0
        p, tick, L = s.p, s.tick, s.L
        fg = s.fg[0 if zfo else 1]
        n = 0
        while not (rem == 0 or p == limit):
            start = p
            tn, init = s.next_tick(tick, zfo)
            tn = max(MIN_TICK, min(MAX_TICK, tn))
            pn = sqrt_at(tn)
            tgt = max(pn, limit) if zfo else min(pn, limit)
            w = word_at.get(n) if word_at else None
            p, ain, aout, f = step(p, tgt, L, rem, s.fee, w)
            n += 1
            if spec > 0:
                rem -= aout; calc -= ain + f
            else:
                rem += ain + f; calc += aout
            if L > 0: fg = (fg + f * Q128 // L) % U256
            if p == pn:
                if init:
                    net = s.ticks[tn]
                    L += -net if zfo else net
                tick = tn - 1 if zfo else tn
            elif p != start:
                tick = tick_at(p)
        s.p, s.tick, s.L = p, tick, L
        s.fg[0 if zfo else 1] = fg
        a_spec = spec - rem
        d = (calc, a_spec) if zfo != (spec < 0) else (a_spec, calc)
        for x in d:
            if not (-(1 << 127) <= x < (1 << 127)): raise Revert('SafeCastOverflow')
        return d

    def donate(s, a0, a1):
        if s.L == 0: raise Revert('NoLiquidityToReceiveFees')
        if a0 >= 1 << 127 or a1 >= 1 << 127: raise Revert('SafeCastOverflow')
        if a0: s.fg[0] = (s.fg[0] + a0 * Q128 // s.L) % U256
        if a1: s.fg[1] = (s.fg[1] + a1 * Q128 // s.L) % U256
        return (-a0, -a1)


P0 = 249814948681787730560168832654246943025507189998
LIQ = 111784961187105461123044393390


def run(fee, amount_in, tight, word=None):
    out = {}
    pl = Pool(fee)

    def snap(tag):
        out[tag + '.feeGrowthGlobal0X128'] = str(pl.fg[0]); out[tag + '.feeGrowthGlobal1X128'] = str(pl.fg[1])
        out[tag + '.liquidity'] = str(pl.L); out[tag + '.slot0.sqrtPriceX96'] = str(pl.p); out[tag + '.slot0.tick'] = str(pl.tick)

    def logd(tag, d, swap):
        out[tag + '.callerDelta.amount0'] = str(d[0]); out[tag + '.callerDelta.amount1'] = str(d[1])
        if swap:
            out[tag + '.log.amount0'] = str(d[0]); out[tag + '.log.amount1'] = str(d[1])
            out[tag + '.log.sqrtPriceX96'] = str(pl.p); out[tag + '.log.liquidity'] = str(pl.L)
            out[tag + '.log.tick'] = str(pl.tick); out[tag + '.log.fee'] = str(fee)
    try:
        out['s1.initialize.tick'] = str(pl.initialize(P0)); out['s1.initialize.sqrtPriceX96'] = str(P0)
        logd('s2', pl.modify(851942, 884709, LIQ), False); snap('s2')
        logd('s3', pl.swap(False, amount_in, MAX_P - 1, {1: word} if word is not None else None), True); snap('s3')
        logd('s4', pl.donate(1, 1), False); snap('s4')
        if tight:
            logd('s4b', pl.donate(0, 1 << 97), False); snap('s4b')
        logd('s5', pl.swap(True, 1000, MIN_P + 1), True); snap('s5')
        if not tight:
            logd('s6', pl.donate(0, 1 << 97), False); snap('s6')
    except Revert as e:
        out['revert'] = str(e)
    return out


if __name__ == '__main__':
    res = {'current': run(3000, -2000, False), 'tight': run(0, -((1 << 127) - 1), True), 'tight128': run(0, -(1 << 127), True),
           'aux': {'sqrtAt851942': str(sqrt_at(851942)), 'sqrtAt884709': str(sqrt_at(884709)),
                   'trueWideWord': str(amt1(sqrt_at(851942), sqrt_at(884709), LIQ, True)), 'wideProductBits': (LIQ * (sqrt_at(884709) - sqrt_at(851942))).bit_length()}}
    json.dump(res, open(sys.argv[1], 'w'), indent=1, sort_keys=True)
    print('written', sys.argv[1])
