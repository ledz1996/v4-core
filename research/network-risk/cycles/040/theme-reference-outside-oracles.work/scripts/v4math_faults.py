"""Measure the v4math checks: plant one fault at a time in v4math (in memory) and count how many of the authors' 82
vectors fail and whether the fresh integer arithmetic notices. Writes out/v4math-faults.json."""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import v4math_vectors as X
V = X.V
orig = {k: getattr(V, k) for k in dir(V) if callable(getattr(V, k)) and not k.startswith('_')}
def restore():
    for k, f in orig.items(): setattr(V, k, f)
F = []
def fault(name):
    def deco(f): F.append((name, f)); return f
    return deco
@fault('mulDiv: wide branch returns one less (512 bit path only)')
def _1():
    o = orig['mul_div']
    def bad(a, b, d):
        r = o(a, b, d); return (r - 1) & V.MASK if (a * b) >> 256 and r else r
    V.mul_div = bad
@fault('mulDivRoundingUp: never rounds up')
def _2(): V.mul_div_rounding_up = lambda a, b, d: orig['mul_div'](a, b, d)
@fault('getAmount1Delta: rounds up when asked to round down')
def _3():
    o = orig['amount1_delta']; V.amount1_delta = lambda pa, pb, l, up: o(pa, pb, l, True)
@fault('getAmount0Delta: rounds down when asked to round up')
def _4():
    o = orig['amount0_delta']; V.amount0_delta = lambda pa, pb, l, up: o(pa, pb, l, False)
@fault('getSqrtPriceAtTick: one unit low for odd negative ticks')
def _5():
    o = orig['get_sqrt_price_at_tick']
    def bad(t):
        r = o(t); return r - 1 if (t < 0 and t % 2) else r
    V.get_sqrt_price_at_tick = bad
@fault('getTickAtSqrtPrice: returns the lower candidate tick always')
def _6():
    o = orig['get_tick_at_sqrt_price']
    def bad(p):
        t = o(p); return t - 1 if orig['get_sqrt_price_at_tick'](t) == p and t > V.MIN_TICK else t
    V.get_tick_at_sqrt_price = bad
@fault('getNextSqrtPriceFromAmount1RoundingDown: quotient rounded down when removing')
def _7():
    o = orig['next_price_amount1_rounding_down']
    def bad(p, l, amt, add_):
        if add_ or l == 0: return o(p, l, amt, add_)
        q = (amt << 96) // l
        if not p > q: raise V.Revert('NotEnoughLiquidity')
        return p - q
    V.next_price_amount1_rounding_down = bad
@fault('computeSwapStep: fee rounded down on the capped exact input path')
def _8():
    o = orig['compute_swap_step']
    def bad(pc, pt, l, rem, fee):
        pn, ain, aout, f = o(pc, pt, l, rem, fee)
        if rem < 0 and pn == pt and fee not in (0, 10 ** 6) and (ain * fee) % (10 ** 6 - fee): f -= 1
        return pn, ain, aout, f
    V.compute_swap_step = bad
@fault('mostSignificantBit: off by one for bit 255')
def _9():
    o = orig['most_significant_bit']; V.most_significant_bit = lambda x: 254 if x >> 255 else o(x)
@fault('divRoundingUp: no round up when the divisor is 2^256-1')
def _10():
    o = orig['div_rounding_up']; V.div_rounding_up = lambda x, y: (x // y if y == V.MASK else o(x, y))
out = []
for name, f in F:
    restore(); f()
    a = X.run_A(); fails = [r['fn'] for r in a if r['status'] != 'pass']
    try: fresh, bad = X.run_B(seed=4003, n=3000); fm = sum(v.get('mismatch', 0) for v in fresh.values())
    except Exception as e: fm = f'exception {type(e).__name__}'
    out.append({'fault': name, 'authorsVectorsFailing': len(fails), 'first': fails[:3], 'freshArithmeticMismatches': fm})
    print(name, '| authors:', len(fails), '| fresh:', fm, flush=True)
restore()
summ = {'faults': len(out), 'caughtByAuthorsVectors': sum(1 for o in out if o['authorsVectorsFailing']), 'caughtByFreshArithmetic': sum(1 for o in out if o['freshArithmeticMismatches'] not in (0,)),
        'caughtByNeither': [o['fault'] for o in out if not o['authorsVectorsFailing'] and o['freshArithmeticMismatches'] == 0]}
json.dump({'summary': summ, 'faults': out}, open(os.path.join(HERE, '..', 'out', 'v4math-faults.json'), 'w'), indent=1); print(json.dumps(summ))
