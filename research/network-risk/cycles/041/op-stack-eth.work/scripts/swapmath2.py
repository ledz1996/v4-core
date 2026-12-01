"""Second transcription of the swap math of src/libraries (SwapMath.sol:50-110, SqrtPriceMath.sol:31-256, Pool.sol:279-447,
TickBitmap.sol:17-121, ProtocolFeeLibrary.sol:17-46), written for cycle 41 with exact Python integers and floor/ceil
divisions. It shares no code with tools/opdiff/v4math.py, which emulates the EVM word operations one by one."""
from decimal import Decimal, getcontext
getcontext().prec = 90
W = 1 << 256; U160 = (1 << 160) - 1; Q96 = 1 << 96; PIPS = 10 ** 6
class Rev(Exception): pass
def cdiv(a, b): return -((-a) // b)
def mul_div(a, b, d):
    r = a * b // d
    if d == 0 or r >= W: raise Rev("mulDiv")
    return r
def mul_div_up(a, b, d):
    r = cdiv(a * b, d)
    if d == 0 or a * b // d >= W or r >= W: raise Rev("mulDivUp")
    return r
def amount0(pa, pb, L, up):
    if pa > pb: pa, pb = pb, pa
    if pa == 0: raise Rev("InvalidPrice")
    n1 = L << 96; n2 = pb - pa
    return cdiv(mul_div_up(n1, n2, pb), pa) if up else mul_div(n1, n2, pb) // pa
def amount1(pa, pb, L, up):
    d = abs(pa - pb)
    return cdiv(L * d, Q96) if up else L * d // Q96
def next_amount0_up(p, L, amt, add):
    if amt == 0: return p
    n1 = L << 96; prod = amt * p
    if add:
        if prod < W and n1 + prod < W: return mul_div_up(n1, p, n1 + prod)
        return cdiv(n1, n1 // p + amt)
    if not (prod < W and n1 > prod): raise Rev("PriceOverflow")
    r = mul_div_up(n1, p, n1 - prod)
    if r > U160: raise Rev("cast")
    return r
def next_amount1_down(p, L, amt, add):
    if add:
        r = p + (amt << 96) // L
        if r > U160: raise Rev("cast")
        return r
    qt = cdiv(amt << 96, L)
    if not p > qt: raise Rev("NotEnoughLiquidity")
    return p - qt
def next_from_input(p, L, a, z):
    if p == 0 or L == 0: raise Rev("InvalidPriceOrLiquidity")
    return next_amount0_up(p, L, a, True) if z else next_amount1_down(p, L, a, True)
def next_from_output(p, L, a, z):
    if p == 0 or L == 0: raise Rev("InvalidPriceOrLiquidity")
    return next_amount1_down(p, L, a, False) if z else next_amount0_up(p, L, a, False)
def step(cur, target, L, rem, fee):
    """SwapMath.computeSwapStep. rem < 0 is exact input. Returns (next, amountIn, amountOut, feeAmount)."""
    z = cur >= target
    if rem < 0:
        less = (-rem) * (PIPS - fee) // PIPS
        ain = amount0(target, cur, L, True) if z else amount1(cur, target, L, True)
        if less >= ain:
            nxt = target; f = ain if fee == PIPS else mul_div_up(ain, fee, PIPS - fee)
        else:
            ain = less; nxt = next_from_input(cur, L, less, z); f = (-rem) - ain
        aout = amount1(nxt, cur, L, False) if z else amount0(cur, nxt, L, False)
    else:
        aout = amount1(target, cur, L, False) if z else amount0(cur, target, L, False)
        if rem >= aout: nxt = target
        else:
            aout = rem; nxt = next_from_output(cur, L, aout, z)
        ain = amount0(nxt, cur, L, True) if z else amount1(cur, nxt, L, True)
        f = mul_div_up(ain, fee, PIPS - fee)
    return nxt, ain, aout, f
def compress(tick, sp): return tick // sp          # floor division is round toward negative infinity
def next_tick_in_word(word_of, tick, sp, lte):
    """TickBitmap.nextInitializedTickWithinOneWord. word_of(wordPos) returns the stored word. Returns (next, initialized, wordPos)."""
    c = compress(tick, sp)
    if lte:
        wp, bp = c >> 8, c & 255; masked = word_of(wp) & ((1 << (bp + 1)) - 1)
        if masked: return (c - (bp - (masked.bit_length() - 1))) * sp, True, wp
        return (c - bp) * sp, False, wp
    c += 1; wp, bp = c >> 8, c & 255; masked = word_of(wp) & ~((1 << bp) - 1) & (W - 1)
    if masked: return (c + ((masked & -masked).bit_length() - 1 - bp)) * sp, True, wp
    return (c + (255 - bp)) * sp, False, wp
def price_at_tick_real(tick):
    """sqrt(1.0001^tick) * 2^96 as a Decimal with 90 digits: the quantity TickMath approximates."""
    return (Decimal("1.0001") ** tick).sqrt() * Decimal(Q96)
def tick_of_price_real(p):
    x = (Decimal(p) / Decimal(Q96)); t = (2 * x.ln() / Decimal("1.0001").ln())
    return int(t.to_integral_value(rounding="ROUND_FLOOR")), t
def single_step_swap(pre, spec, z, target, fee):
    """pre: dict sqrtP, tick, L, fg (fee growth of the input side), pf (packed protocol fee). Follows Pool.swap for one loop turn that does
    not reach target. Returns dict or None when the step reaches the target."""
    pf = (pre["pf"] & 0xfff) if z else (pre["pf"] >> 12)
    nxt, ain, aout, f = step(pre["sqrtP"], target, pre["L"], spec, fee)
    if nxt == target: return None
    if spec > 0: rem = spec - aout; calc = -(ain + f)
    else: rem = spec + ain + f; calc = aout
    if rem != 0: return None
    toprot = 0
    if pf > 0:
        toprot = f if fee == pf else (ain + f) * pf // PIPS
        f -= toprot
    fg = (pre["fg"] + f * (1 << 128) // pre["L"]) % W if pre["L"] > 0 else pre["fg"]
    if z != (spec < 0): a0, a1 = calc, spec
    else: a0, a1 = spec, calc
    return {"sqrtP": nxt, "amount0": a0, "amount1": a1, "fg": fg, "amountIn": ain, "amountOut": aout, "lpFeeAmount": f, "toProtocol": toprot}
