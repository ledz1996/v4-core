"""Measures the R3 harness: node answers for a set of scenarios and ticks are fetched once,
then faults are planted one at a time in v4math.py in memory and the comparison is repeated.
Usage: python3 r3_faults.py <out.json> <url> <scenarios>"""
import sys, json, random
import r3_swap as R, r3_tick as T
from rpclib import build, head
m = R.m
MASK = (1 << 256) - 1
orig = {k: getattr(m, k) for k in ('mul_div', 'mul_div_rounding_up', 'div_rounding_up', 'amount1_delta', 'amount0_delta', 'get_sqrt_price_at_tick', 'get_tick_at_sqrt_price',
                                   'next_price_amount0_rounding_up', 'next_price_amount1_rounding_down', 'abs_diff', 'compute_swap_step', 'most_significant_bit')}

def f_muldiv_up(a, b, d):
    r = orig['mul_div'](a, b, d)
    return r + 1 if (a * b) % d and (a * b) >> 256 else r
def f_muldiv_roundup(a, b, d): return orig['mul_div'](a, b, d)
def f_divup(x, y): return x // y if y else 0
def f_amount1(pa, pb, L, up): return orig['amount1_delta'](pa, pb, L, False)
def f_amount0(pa, pb, L, up): return orig['amount0_delta'](pa, pb, L, not up)
def f_sqrt(t):
    p = orig['get_sqrt_price_at_tick'](t)
    return p - 1 if t % 4096 == 1 else p
def f_tick(p):
    t = orig['get_tick_at_sqrt_price'](p)
    return t - 1 if orig['get_sqrt_price_at_tick'](t) == p and t % 3 == 0 else t
def f_next0(p, L, amount, add_):
    r = orig['next_price_amount0_rounding_up'](p, L, amount, add_)
    return r - 1 if add_ and amount and r > 1 else r
def f_next1(p, L, amount, add_):
    r = orig['next_price_amount1_rounding_down'](p, L, amount, add_)
    return r + 1 if not add_ else r
def f_step(pc, pt, L, rem, fee):
    pn, ain, aout, f = orig['compute_swap_step'](pc, pt, L, rem, fee)
    return pn, ain, aout, (f + 1 if rem > 0 and f else f)
def f_msb(x):
    r = orig['most_significant_bit'](x)
    return r - 1 if r == 191 else r
FAULTS = [('mulDiv one too high in the 512 bit branch when inexact', 'mul_div', f_muldiv_up), ('mulDivRoundingUp does not round up', 'mul_div_rounding_up', f_muldiv_roundup),
          ('divRoundingUp rounds down', 'div_rounding_up', f_divup), ('getAmount1Delta never rounds up', 'amount1_delta', f_amount1), ('getAmount0Delta rounds the other way', 'amount0_delta', f_amount0),
          ('getSqrtPriceAtTick one unit low on one tick in 4096', 'get_sqrt_price_at_tick', f_sqrt), ('getTickAtSqrtPrice one tick low at exact tick prices of every third tick', 'get_tick_at_sqrt_price', f_tick),
          ('next price from amount0 one unit low when adding', 'next_price_amount0_rounding_up', f_next0), ('next price from amount1 one unit high when removing', 'next_price_amount1_rounding_down', f_next1),
          ('exact output fee one unit high', 'compute_swap_step', f_step), ('mostSignificantBit wrong for bit 191', 'most_significant_bit', f_msb)]

def main(out, url, n):
    b = build(url); blk, bh, _ = head(url)
    rnd = random.Random(77); S = [R.scenario(rnd) for _ in range(n)]
    bufs = [R.run(url, blk, sc) for sc in S]
    ticks = list(range(-887272, 887273, 997)) + [1, 4097, -4095, 8193]
    sel_s = bytes.fromhex(T.ART['methodIdentifiers']['getSqrtPriceAtTick(int24)']); sel_t = bytes.fromhex(T.ART['methodIdentifiers']['getTickAtSqrtPrice(uint160)'])
    got_s = T.call(url, blk, sel_s, ticks)
    prices = [x for p in got_s for x in (p - 1, p, p + 1)][:4000]
    got_t = T.call(url, blk, sel_t, prices)
    def count():
        k = 0
        for sc, buf in zip(S, bufs):
            try: bad, _ = R.check(sc, buf)
            except Exception: bad = ['exception']  # noqa
            k += bool(bad)
        ks = sum(1 for t, g in zip(ticks, got_s) if T.want_sqrt(t) != g)
        kt = sum(1 for p, g in zip(prices, got_t) if T.want_tick(p) != g)
        return k, ks, kt
    rep = {'url': url, 'build': b, 'block': blk, 'blockHash': bh, 'scenarios': n, 'ticks': len(ticks), 'prices': len(prices), 'unmutated': count(), 'faults': []}
    for name, fn, repl in FAULTS:
        setattr(m, fn, repl); k = count(); setattr(m, fn, orig[fn])
        rep['faults'].append({'fault': name, 'scenariosDiffering': k[0], 'ticksDiffering': k[1], 'pricesDiffering': k[2], 'caught': sum(k) > 0}); print(name, k, flush=True)
    rep['caught'] = sum(f['caught'] for f in rep['faults']); rep['planted'] = len(FAULTS)
    json.dump(rep, open(out, 'w'), indent=1); print('unmutated', rep['unmutated'], rep['caught'], 'of', rep['planted'])

if __name__ == '__main__': main(sys.argv[1], sys.argv[2], int(sys.argv[3]))
