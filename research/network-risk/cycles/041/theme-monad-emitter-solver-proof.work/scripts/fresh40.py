"""Integer arithmetic written fresh for cycle 40 from the formulas in src/libraries (TickMath.sol:57-111, SqrtPriceMath.sol,
SwapMath.sol:51-108, Pool.sol:277-463 and :466-480, FullMath.sol, UnsafeMath.sol, TickBitmap.sol). It imports nothing from
research/network-risk/tools/opdiff (no pyevm.py, no v4math.py, no evm.py) and uses Python integers, floor and ceiling division
instead of the opcode sequence of FullMath. getTickAtSqrtPrice is the definition (greatest tick whose price is not above the
input) found by bisection, not the logarithm of the source."""
U256 = 1 << 256; Q96 = 1 << 96; Q128 = 1 << 128; U160 = (1 << 160) - 1
MIN_TICK, MAX_TICK = -887272, 887272
MIN_SQRT_PRICE = 4295128739
MAX_SQRT_PRICE = 1461446703485210103287273052203988822378723970342
MAX_SWAP_FEE = 10 ** 6
class Revert(Exception): pass
_K = [0xfffcb933bd6fad37aa2d162d1a594001, 0xfff97272373d413259a46990580e213a, 0xfff2e50f5f656932ef12357cf3c7fdcc,
      0xffe5caca7e10e4e61c3624eaa0941cd0, 0xffcb9843d60f6159c9db58835c926644, 0xff973b41fa98c081472e6896dfb254c0,
      0xff2ea16466c96a3843ec78b326b52861, 0xfe5dee046a99a2a811c461f1969c3053, 0xfcbe86c7900a88aedcffc83b479aa3a4,
      0xf987a7253ac413176f2b074cf7815e54, 0xf3392b0822b70005940c7a398e4b70f3, 0xe7159475a2c29b7443b29c7fa6e889d9,
      0xd097f3bdfd2022b8845ad8f792aa5825, 0xa9f746462d870fdf8a65dc1f90e061e5, 0x70d869a156d2a1b890bb3df62baf32f7,
      0x31be135f97d08fd981231505542fcfa6, 0x9aa508b5b7a84e1c677de54f3e99bc9, 0x5d6af8dedb81196699c329225ee604,
      0x2216e584f5fa1ea926041bedfe98, 0x48a170391f7dc42444e8fa2]
def sqrt_at_tick(t):
    a = -t if t < 0 else t
    if a > MAX_TICK: raise Revert('InvalidTick')
    p = Q128
    for i, k in enumerate(_K):
        if a >> i & 1: p = (p * k) >> 128
    if t > 0: p = (U256 - 1) // p
    return (p + (1 << 32) - 1) >> 32
def tick_at_sqrt(p):
    if not (MIN_SQRT_PRICE <= p < MAX_SQRT_PRICE): raise Revert('InvalidSqrtPrice')
    lo, hi = MIN_TICK, MAX_TICK                    # invariant: price(lo) <= p < price(hi + 1)
    while lo < hi:
        m = (lo + hi + 1) >> 1
        if sqrt_at_tick(m) <= p: lo = m
        else: hi = m - 1
    return lo
def muldiv(a, b, d):
    if d == 0: raise Revert('mulDiv denominator')
    q = a * b // d
    if q >= U256: raise Revert('mulDiv overflow')
    return q
def muldiv_up(a, b, d):
    if d == 0: raise Revert('mulDiv denominator')
    q = -(-(a * b) // d)
    if a * b // d >= U256 or q >= U256: raise Revert('mulDiv overflow')
    return q
def amount0_delta(pa, pb, L, up):
    if pa > pb: pa, pb = pb, pa
    if pa == 0: raise Revert('InvalidPrice')
    n1 = L << 96; n2 = pb - pa
    if up: return -(-muldiv_up(n1, n2, pb) // pa)
    return muldiv(n1, n2, pb) // pa
def amount1_delta(pa, pb, L, up):
    n = abs(pa - pb)
    if L * n // Q96 >= U256: raise Revert('mulDiv overflow')      # require(denominator > prod1), FullMath.sol:30
    return -(-(L * n) // Q96) if up else L * n // Q96
def next_from_amount0_up(p, L, amount, add):
    if amount == 0: return p
    n1 = L << 96
    if add:
        prod = amount * p
        if prod < U256:
            den = n1 + prod
            if den < U256: return muldiv_up(n1, p, den)
        return -(-n1 // (n1 // p + amount))
    prod = amount * p
    if prod >= U256 or n1 <= prod: raise Revert('PriceOverflow')
    r = muldiv_up(n1, p, n1 - prod)
    if r > U160: raise Revert('SafeCast')
    return r
def next_from_amount1_down(p, L, amount, add):
    if add:
        q = (amount << 96) // L if amount <= U160 else muldiv(amount, Q96, L)
        r = p + q
        if r >= U256: raise Revert('panic add')
        if r > U160: raise Revert('SafeCast')
        return r
    q = -(-(amount << 96) // L) if amount <= U160 else muldiv_up(amount, Q96, L)
    if p <= q: raise Revert('NotEnoughLiquidity')
    return p - q
def next_from_input(p, L, a, zfo):
    if p == 0 or L == 0: raise Revert('InvalidPriceOrLiquidity')
    return next_from_amount0_up(p, L, a, True) if zfo else next_from_amount1_down(p, L, a, True)
def next_from_output(p, L, a, zfo):
    if p == 0 or L == 0: raise Revert('InvalidPriceOrLiquidity')
    return next_from_amount1_down(p, L, a, False) if zfo else next_from_amount0_up(p, L, a, False)
def swap_step(cur, tgt, L, remaining, fee):
    """SwapMath.computeSwapStep: returns (next, amountIn, amountOut, feeAmount)."""
    zfo = cur >= tgt
    if remaining < 0:
        less = muldiv(-remaining, MAX_SWAP_FEE - fee, MAX_SWAP_FEE)
        ain = amount0_delta(tgt, cur, L, True) if zfo else amount1_delta(cur, tgt, L, True)
        if less >= ain:
            nxt = tgt
            f = ain if fee == MAX_SWAP_FEE else muldiv_up(ain, fee, MAX_SWAP_FEE - fee)
        else:
            ain = less
            nxt = next_from_input(cur, L, less, zfo)
            f = -remaining - ain
        aout = amount1_delta(nxt, cur, L, False) if zfo else amount0_delta(cur, nxt, L, False)
    else:
        aout = amount1_delta(tgt, cur, L, False) if zfo else amount0_delta(cur, tgt, L, False)
        if remaining >= aout: nxt = tgt
        else:
            aout = remaining
            nxt = next_from_output(cur, L, aout, zfo)
        ain = amount0_delta(nxt, cur, L, True) if zfo else amount1_delta(cur, nxt, L, True)
        f = muldiv_up(ain, fee, MAX_SWAP_FEE - fee)
    return nxt, ain, aout, f
def _floordiv(a, b): return a // b            # Python floors; TickBitmap.compress rounds toward minus infinity
def next_tick_in_word(bitmap, tick, spacing, lte):
    """TickBitmap.nextInitializedTickWithinOneWord; bitmap maps int16 word position to the 256 bit word."""
    c = _floordiv(tick, spacing)
    if lte:
        word, bit = c >> 8, c & 255
        masked = bitmap.get(word, 0) & ((1 << (bit + 1)) - 1)
        if masked: return (c - (bit - (masked.bit_length() - 1))) * spacing, True
        return (c - bit) * spacing, False
    c += 1
    word, bit = c >> 8, c & 255
    masked = bitmap.get(word, 0) & ~((1 << bit) - 1) & (U256 - 1)
    if masked: return (c + ((masked & -masked).bit_length() - 1 - bit)) * spacing, True
    return (c + (255 - bit)) * spacing, False
def i128(x):
    if not -(1 << 127) <= x < (1 << 127): raise Revert('SafeCast int128')
    return x
def swap(pool, zfo, amount, limit, spacing):
    """Pool.swap on pool = {price, tick, L, fee, protoFee(24 bit word), fg0, fg1, bitmap{}, ticks{tick: [net, fgo0, fgo1]}}.
    Returns (delta0, delta1, amountToProtocol) and updates pool. Protocol fee must be zero in these cases."""
    assert pool.get('protoFee', 0) == 0
    fee = pool['fee']; price = pool['price']; tick = pool['tick']; L = pool['L']
    if fee >= MAX_SWAP_FEE and amount > 0: raise Revert('InvalidFeeForExactOut')
    if amount == 0: return 0, 0, 0
    if zfo:
        if limit >= price: raise Revert('PriceLimitAlreadyExceeded')
        if limit <= MIN_SQRT_PRICE: raise Revert('PriceLimitOutOfBounds')
    else:
        if limit <= price: raise Revert('PriceLimitAlreadyExceeded')
        if limit >= MAX_SQRT_PRICE: raise Revert('PriceLimitOutOfBounds')
    remaining = amount; calc = 0; fg = pool['fg0'] if zfo else pool['fg1']; steps = []
    while not (remaining == 0 or price == limit):
        start = price
        tn, init = next_tick_in_word(pool['bitmap'], tick, spacing, zfo)
        tn = max(MIN_TICK, min(MAX_TICK, tn))
        pn = sqrt_at_tick(tn)
        tgt = (pn if pn >= limit else limit) if zfo else (pn if pn < limit else limit)
        price, ain, aout, f = swap_step(price, tgt, L, remaining, fee)
        steps.append({'start': start, 'target': tgt, 'L': L, 'next': price, 'in': ain, 'out': aout, 'fee': f, 'wideAmount1': L * abs(tgt - start) >= U256})
        if amount > 0:
            remaining -= aout; calc -= ain + f
        else:
            remaining += ain + f; calc += aout
        if not -(1 << 255) <= calc < (1 << 255) or ain + f >= (1 << 255) or aout >= (1 << 255): raise Revert('SafeCast int256')
        if L > 0: fg = (fg + (f * Q128) % U256 // L) % U256
        if price == pn:
            if init:
                t = pool['ticks'][tn]
                if zfo: t[1], t[2] = (fg - t[1]) % U256, (pool['fg1'] - t[2]) % U256
                else: t[1], t[2] = (pool['fg0'] - t[1]) % U256, (fg - t[2]) % U256
                net = -t[0] if zfo else t[0]
                L = L + net
                if not 0 <= L < (1 << 128): raise Revert('SafeCastOverflow liquidity')
            tick = tn - 1 if zfo else tn
        elif price != start:
            tick = tick_at_sqrt(price)
    pool['price'] = price; pool['tick'] = tick; pool['L'] = L
    if zfo: pool['fg0'] = fg
    else: pool['fg1'] = fg
    spec = amount - remaining
    if zfo != (amount < 0): d0, d1 = i128(calc), i128(spec)
    else: d0, d1 = i128(spec), i128(calc)
    pool['steps'] = steps
    return d0, d1, 0
def donate(pool, a0, a1):
    """Pool.donate (Pool.sol:466-480): returns (delta0, delta1), updates fee growth."""
    L = pool['L']
    if L == 0: raise Revert('NoLiquidityToReceiveFees')
    if a0 >= (1 << 127) or a1 >= (1 << 127): raise Revert('SafeCast int128')
    if a0 > 0: pool['fg0'] = (pool['fg0'] + (a0 * Q128) % U256 // L) % U256
    if a1 > 0: pool['fg1'] = (pool['fg1'] + (a1 * Q128) % U256 // L) % U256
    return -a0, -a1
if __name__ == '__main__':
    from fractions import Fraction
    import math
    assert sqrt_at_tick(MIN_TICK) == MIN_SQRT_PRICE and sqrt_at_tick(MAX_TICK) == MAX_SQRT_PRICE, 'constants of TickMath.sol:31-33'
    # outside anchor: sqrt(1.0001^t) * 2^96 by exact integer square root of a 400 bit fixed point power, within one unit of the Q64.96 price or a relative error below 1e-15
    for t in (-887272, -500000, -32767, -1, 0, 1, 32767, 851941, 851942, 884709, 887272):
        num, den = (10001 ** abs(t), 10000 ** abs(t)) if t >= 0 else (10000 ** abs(t), 10001 ** abs(t))
        exact = math.isqrt((num << 400) // den)            # sqrt(price) * 2^200
        got = sqrt_at_tick(t) << 104
        assert abs(got - exact) <= (1 << 104) or abs(got - exact) * 10 ** 15 < exact, t
    for t in (-887272, -1, 0, 1, 851941, 851942, 884709, 887271):
        assert tick_at_sqrt(sqrt_at_tick(t)) == t and (t == MIN_TICK or tick_at_sqrt(sqrt_at_tick(t) - 1) == t - 1)
    print('fresh40 self-check ok')
