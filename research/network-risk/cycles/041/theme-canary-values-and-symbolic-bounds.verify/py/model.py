# Independent integer transcription of src/ written by the verifier of cycle 41.
# Shares no code with tools/opdiff or the unit's work directory.
import json, sys
M256 = (1 << 256) - 1
Q96 = 1 << 96; Q128 = 1 << 128
MIN_TICK, MAX_TICK = -887272, 887272
MIN_SQRT, MAX_SQRT = 4295128739, 1461446703485210103287273052203988822378723970342
MAXFEE = 10**6
C = [0xfff97272373d413259a46990580e213a,0xfff2e50f5f656932ef12357cf3c7fdcc,0xffe5caca7e10e4e61c3624eaa0941cd0,
0xffcb9843d60f6159c9db58835c926644,0xff973b41fa98c081472e6896dfb254c0,0xff2ea16466c96a3843ec78b326b52861,
0xfe5dee046a99a2a811c461f1969c3053,0xfcbe86c7900a88aedcffc83b479aa3a4,0xf987a7253ac413176f2b074cf7815e54,
0xf3392b0822b70005940c7a398e4b70f3,0xe7159475a2c29b7443b29c7fa6e889d9,0xd097f3bdfd2022b8845ad8f792aa5825,
0xa9f746462d870fdf8a65dc1f90e061e5,0x70d869a156d2a1b890bb3df62baf32f7,0x31be135f97d08fd981231505542fcfa6,
0x9aa508b5b7a84e1c677de54f3e99bc9,0x5d6af8dedb81196699c329225ee604,0x2216e584f5fa1ea926041bedfe98,0x48a170391f7dc42444e8fa2]
class Rev(Exception): pass
def sqrt_at(t):  # TickMath.sol:57-114
    a = abs(t)
    if a > MAX_TICK: raise Rev('InvalidTick')
    p = 0xfffcb933bd6fad37aa2d162d1a594001 if a & 1 else Q128
    for i, c in enumerate(C):
        if a & (2 << i): p = (p * c) >> 128
    if t > 0: p = M256 // p
    return (p + (1 << 32) - 1) >> 32
def tick_at(s):  # spec of TickMath.sol:116-120, by bisection (different algorithm)
    if not (MIN_SQRT <= s < MAX_SQRT): raise Rev('InvalidSqrtPrice')
    lo, hi = MIN_TICK, MAX_TICK
    while lo < hi:
        m = (lo + hi + 1) // 2
        if sqrt_at(m) <= s: lo = m
        else: hi = m - 1
    return lo
def mdiv(a, b, d):
    if d == 0: raise Rev('div0')
    r = a * b // d
    if r > M256: raise Rev('mulDiv overflow')
    return r
def mdivup(a, b, d):
    r = mdiv(a, b, d)
    if (a * b) % d: r += 1
    if r > M256: raise Rev('overflow')
    return r
def divup(x, y): return x // y + (1 if x % y else 0)
def amt0(a, b, L, up):  # SqrtPriceMath.sol:188-211
    if a > b: a, b = b, a
    if a == 0: raise Rev('InvalidPrice')
    n1 = L << 96; n2 = b - a
    return divup(mdivup(n1, n2, b), a) if up else mdiv(n1, n2, b) // a
def amt1(a, b, L, up, w=None):  # SqrtPriceMath.sol:234-254
    if w is not None: return w
    num = abs(a - b)
    r = mdiv(L, num, Q96)
    return r + (1 if (up and (L * num) % Q96) else 0)
def next0up(s, L, amount, add):  # :31-74
    if amount == 0: return s
    n1 = L << 96
    if add:
        prod = amount * s
        if prod <= M256 and n1 + prod <= M256:
            return mdivup(n1, s, n1 + prod)
        return divup(n1, n1 // s + amount)
    prod = amount * s
    if prod > M256 or n1 <= prod: raise Rev('PriceOverflow')
    r = mdivup(n1, s, n1 - prod)
    if r >= 1 << 160: raise Rev('SafeCast')
    return r
def next1down(s, L, amount, add):  # :86-120
    if add:
        q = (amount << 96) // L
        r = s + q
        if r >= 1 << 160: raise Rev('SafeCast')
        return r
    q = divup(amount << 96, L)
    if s <= q: raise Rev('NotEnoughLiquidity')
    return s - q
def step(cur, tgt, L, rem, fee, w=None):  # SwapMath.sol:51-107
    zf = cur >= tgt; exin = rem < 0
    if exin:
        less = mdiv(-rem, MAXFEE - fee, MAXFEE)
        ain = amt0(tgt, cur, L, True) if zf else amt1(cur, tgt, L, True, w)
        if less >= ain:
            nxt = tgt
            feeamt = ain if fee == MAXFEE else mdivup(ain, fee, MAXFEE - fee)
        else:
            ain = less
            if cur == 0 or L == 0: raise Rev('InvalidPriceOrLiquidity')
            nxt = next0up(cur, L, less, True) if zf else next1down(cur, L, less, True)
            feeamt = -rem - ain
        aout = amt1(nxt, cur, L, False) if zf else amt0(cur, nxt, L, False)
    else:
        aout = amt1(tgt, cur, L, False) if zf else amt0(cur, tgt, L, False)
        if rem >= aout: nxt = tgt
        else:
            aout = rem
            if cur == 0 or L == 0: raise Rev('InvalidPriceOrLiquidity')
            nxt = next1down(cur, L, aout, False) if zf else next0up(cur, L, aout, False)
        ain = amt0(nxt, cur, L, True) if zf else amt1(cur, nxt, L, True, w)
        feeamt = mdivup(ain, fee, MAXFEE - fee)
    return nxt, ain, aout, feeamt
def i128(x):
    if not (-(1 << 127) <= x < (1 << 127)): raise Rev('SafeCastOverflow int128')
    return x
class Pool:
    def __init__(s, sqrtp, fee, spacing):
        s.sp = sqrtp; s.tick = tick_at(sqrtp); s.fee = fee; s.ts = spacing
        s.L = 0; s.fg = [0, 0]; s.ticks = {}  # tick -> [liqNet, fgo0, fgo1]
    def next_tick(s, tick, lte):  # TickBitmap.sol:85-121
        comp = tick // s.ts
        inits = sorted(t // s.ts for t in s.ticks)
        if lte:
            word, bit = comp >> 8, comp & 255
            cands = [c for c in inits if c >> 8 == word and c <= comp]
            return (max(cands) * s.ts, True) if cands else ((comp - bit) * s.ts, False)
        comp += 1
        word, bit = comp >> 8, comp & 255
        cands = [c for c in inits if c >> 8 == word and c >= comp]
        return (min(cands) * s.ts, True) if cands else ((comp + 255 - bit) * s.ts, False)
    def add_liq(s, lo, hi, L):
        for t, sign in ((lo, 1), (hi, -1)):
            e = s.ticks.setdefault(t, [0, 0, 0])
            if e[0] == 0 and t not in getattr(s, '_inited', set()):
                if t <= s.tick: e[1], e[2] = s.fg
            e[0] += sign * L
        if s.tick < lo: return (-amt0(sqrt_at(lo), sqrt_at(hi), L, True), 0)
        if s.tick < hi:
            s.L += L
            return (-amt0(s.sp, sqrt_at(hi), L, True), -amt1(sqrt_at(lo), s.sp, L, True))
        return (0, -amt1(sqrt_at(lo), sqrt_at(hi), L, True))
    def donate(s, a0, a1):
        if s.L == 0: raise Rev('NoLiquidityToReceiveFees')
        if a0: s.fg[0] = (s.fg[0] + ((a0 * Q128) & M256) // s.L) & M256
        if a1: s.fg[1] = (s.fg[1] + ((a1 * Q128) & M256) // s.L) & M256
        return (-i128(a0), -i128(a1))
    def swap(s, zf, amt, limit, w_hook=None):  # Pool.sol:279-463, protocol fee 0
        if zf:
            if limit >= s.sp: raise Rev('PriceLimitAlreadyExceeded')
            if limit <= MIN_SQRT: raise Rev('PriceLimitOutOfBounds')
        else:
            if limit <= s.sp: raise Rev('PriceLimitAlreadyExceeded')
            if limit >= MAX_SQRT: raise Rev('PriceLimitOutOfBounds')
        rem = amt; calc = 0; sp, tick, L = s.sp, s.tick, s.L
        fg = s.fg[0] if zf else s.fg[1]; nstep = 0; trace = []
        while not (rem == 0 or sp == limit):
            start = sp
            tn, init = s.next_tick(tick, zf)
            tn = max(MIN_TICK, min(MAX_TICK, tn))
            pn = sqrt_at(tn)
            tgt = (max if zf else min)(pn, limit)
            w = w_hook(nstep, sp, tgt, L) if w_hook else None
            sp, ain, aout, feeamt = step(sp, tgt, L, rem, s.fee, w)
            trace.append(dict(start=start, tgt=tgt, L=L, rem=rem, ain=ain, aout=aout, fee=feeamt, nxt=sp))
            if amt > 0:
                rem -= aout; calc -= ain + feeamt
            else:
                rem += ain + feeamt; calc += aout
            if L > 0: fg = (fg + ((feeamt * Q128) & M256) // L) & M256
            if sp == pn:
                if init:
                    e = s.ticks[tn]
                    if zf: e[1] = fg - e[1] & M256; e[2] = s.fg[1] - e[2] & M256
                    else: e[1] = s.fg[0] - e[1] & M256; e[2] = fg - e[2] & M256
                    net = -e[0] if zf else e[0]
                    L = L + net
                    if L < 0 or L >= 1 << 128: raise Rev('LiquidityMath')
                tick = tn - 1 if zf else tn
            elif sp != start:
                tick = tick_at(sp)
            nstep += 1
        s.sp, s.tick, s.L = sp, tick, L
        if zf: s.fg[0] = fg
        else: s.fg[1] = fg
        if zf != (amt < 0): d = (i128(calc), i128(amt - rem))
        else: d = (i128(amt - rem), i128(calc))
        return dict(amount0=d[0], amount1=d[1], sqrtPriceX96=sp, liquidity=L, tick=tick, fee=s.fee), trace
P0 = 249814948681787730560168832654246943025507189998
LIQ = 111784961187105461123044393390
LO, HI = 851942, 884709
MAXLIM = 1461446703485210103287273052203988822378723970341
def run(seq, fee, w_hook=None):
    p = Pool(P0, fee, 32767); out = {'initTick': p.tick, 'steps': []}
    out['mintDelta'] = p.add_liq(LO, HI, LIQ)
    for op in seq:
        try:
            if op[0] == 'swap':
                log, tr = p.swap(op[1], op[2], op[3], w_hook)
                out['steps'].append(dict(op=str(op), log=log, fg0=p.fg[0], fg1=p.fg[1]))
            else:
                d = p.donate(op[1], op[2])
                out['steps'].append(dict(op=str(op), delta=d, fg0=p.fg[0], fg1=p.fg[1]))
        except Rev as e:
            out['steps'].append(dict(op=str(op), revert=str(e))); break
    return out
MAIN = [('swap', False, -2000, MAXLIM), ('donate', 1, 1), ('swap', True, 1000, MIN_SQRT + 1)]
MAIN_X = MAIN + [('donate', 0, 1 << 97)]
TIGHT = lambda x: [('swap', False, -x, MAXLIM), ('donate', 1, 1), ('donate', 0, 1 << 97), ('swap', True, 1000, MIN_SQRT + 1)]
if __name__ == '__main__':
    res = {'main_fee3000': run(MAIN_X, 3000), 'tight_fee0': run(TIGHT((1 << 127) - 1), 0),
           'tight_fee0_2pow127': run(TIGHT(1 << 127), 0),
           'mustrevert_exactout_oneForZero': run([('swap', False, -((1 << 127) - 1), MAXLIM), ('donate', 1, 1), ('swap', False, (1 << 127) - 1, MAXLIM)], 0)}
    print(json.dumps(res, indent=1, default=str))
