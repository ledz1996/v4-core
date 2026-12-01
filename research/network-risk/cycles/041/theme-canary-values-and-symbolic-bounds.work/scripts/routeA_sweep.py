"""Route A checks: the must-revert exact-output step, and a directed sweep of the wide word at SwapMath.sol:68 for the tight
sequences (amount 2^127-1 and 2^127). Usage: python3 routeA_sweep.py <out.json>"""
import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import routeA as A
out = {'mustRevert': {}, 'sweep': []}
for fee in (3000, 0):
    p = A.Pool(fee); p.initialize(A.P0); p.modify(851942, 884709, A.LIQ)
    try: out['mustRevert'][str(fee)] = str(p.swap(False, (1 << 127) - 1, A.MAX_P - 1))
    except A.Revert as e: out['mustRevert'][str(fee)] = 'revert ' + str(e)
TW = A.amt1(A.sqrt_at(851942), A.sqrt_at(884709), A.LIQ, True)
for amt in ((1 << 127) - 1, 1 << 127):
    base = A.run(0, -amt, True)
    for w in (0, 1, 1993, (1 << 126), (1 << 127) - 2, (1 << 127) - 1, 1 << 127, (1 << 127) + 1, 1 << 128, 1 << 160, TW - 1, TW + 1, (1 << 256) - 1):
        r = A.run(0, -amt, True, word=w)
        diff = [k for k in base if k.startswith('s3.log') and base[k] != r.get(k)]
        st = [k for k in base if base[k] != r.get(k)]
        out['sweep'].append({'amountIn': str(amt), 'word': str(w), 'logDiffers': bool(diff) or 'revert' in r, 'revert': r.get('revert'), 'logFieldsDiffering': diff, 'anyStateDiffers': bool(st)})
for x in out['sweep']: print(x['amountIn'][-4:], int(x['word']).bit_length(), x['logDiffers'], x['anyStateDiffers'], x['revert'], x['logFieldsDiffering'][:4])
print(out['mustRevert'])
json.dump(out, open(sys.argv[1], 'w'), indent=1)
