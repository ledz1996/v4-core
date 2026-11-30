"""H2, exact-output arm: trace a seeded random sample of mined swap transactions (callTracer) and keep every PoolManager
swap frame with amountSpecified > 0. Stops after <want> exact-output frames or <maxtx> traces.
usage: python3 -I h2x.py <seed> <want> <maxtx>"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc40 import R, EP, PM, W
seed, want, maxtx = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
swaps = json.load(open(os.path.join(W, 'out', 'h2-swaps.json')))
txs = sorted({t for b, t, i, p in swaps}); rnd = random.Random(seed); rnd.shuffle(txs)
cv0 = R(EP['official'], 'web3_clientVersion', [])
found = []; n = 0; exin = 0; frames = 0; errs = 0
def walk(nd, acc):
    if (nd.get('to') or '').lower() == PM and (nd.get('input') or '').startswith('0xf3cd914c'): acc.append(nd)
    for c in nd.get('calls', []): walk(c, acc)
    return acc
for h in txs[:maxtx]:
    try: ct = R(EP['official' if n % 2 else 'monadinfra'], 'debug_traceTransaction', [h, {'tracer': 'callTracer', 'tracerConfig': {'withLog': True}}], tries=3)
    except Exception as e: errs += 1; continue
    n += 1
    for f in walk(ct, []):
        frames += 1
        inp = bytes.fromhex(f['input'][2:]); amt = int.from_bytes(inp[4 + 6 * 32:4 + 7 * 32], 'big')
        if amt >> 255 or amt == 0: exin += 1; continue
        found.append({'tx': h, 'input': f['input'], 'output': f.get('output'), 'error': f.get('error'), 'from': f['from'], 'amountSpecified': amt,
                      'logs': [l for l in f.get('logs', [])]})
    if len(found) >= want: break
out = {'seed': seed, 'tracedTxs': n, 'traceErrors': errs, 'swapFrames': frames, 'exactInputFrames': exin, 'exactOutputFrames': found,
       'clientVersionBefore': cv0, 'clientVersionAfter': R(EP['official'], 'web3_clientVersion', [])}
json.dump(out, open(os.path.join(W, 'raw', 'h2x-s%d.json' % seed), 'w'), indent=1)
print({k: v for k, v in out.items() if k != 'exactOutputFrames'}, len(found))
for f in found[:8]: print(f['tx'], f['amountSpecified'], f['error'], (f['output'] or '')[:140])
