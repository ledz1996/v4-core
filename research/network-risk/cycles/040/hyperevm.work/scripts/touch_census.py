"""Which transactions enter the PoolManager without emitting a PoolManager log? debug_traceBlockByNumber with an
enter/exit-only JS tracer on (a) every block that holds a PoolManager log and (b) a seeded random sample of other blocks.
Usage: touch_census.py pm|random <n> <seed>"""
import sys, json, random, time, os
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, 'scripts')
from rpc import *
TR = "{n:0, enter:function(f){ if (toHex(f.getTo()) == '%s') this.n++; }, exit:function(r){}, fault:function(l,d){}, result:function(ctx,db){ return {n:this.n, top: toHex(ctx.to) == '%s'}; }}" % (PM, PM)
logs = json.load(open('raw/pmlogs-A.json'))
pmtx = {l['transactionHash'] for l in logs}; pmblocks = sorted({int(l['blockNumber'], 16) for l in logs})
mode = sys.argv[1]
if mode == 'pm': blocks = pmblocks; tag = 'pm'
else:
    n = int(sys.argv[2]); seed = int(sys.argv[3]); random.seed(seed); s = set(pmblocks); blocks = []
    while len(blocks) < n:
        b = random.randint(45998366, PIN)
        if b not in s: blocks.append(b); s.add(b)
    tag = f'random-{n}-{seed}'
def one(a):
    i, b = a; ep = 'AB'[i % 2]
    for k in range(5):
        try:
            r = call(ep, 'debug_traceBlockByNumber', [hex(b), {'tracer': TR, 'timeout': '120s'}], 200)
            return b, [(x.get('txHash'), x.get('result')) for x in r]
        except Exception as e:
            err = str(e)[:150]; time.sleep(2 + 2 * k)
    return b, err
found = []; ntx = 0; fails = []; t = time.time()
with ThreadPoolExecutor(6) as ex:
    for i, (b, r) in enumerate(ex.map(one, list(enumerate(blocks)))):
        if isinstance(r, str): fails.append((b, r)); continue
        for h, res in r:
            ntx += 1
            if res and (res['n'] or res['top']) and h not in pmtx: found.append({'block': b, 'tx': h, 'enters': res['n'], 'top': res['top']})
        if i % 500 == 0: print(tag, i, len(blocks), ntx, len(found), len(fails), round(time.time() - t), flush=True)
out = {'mode': tag, 'blocks': len(blocks), 'transactions': ntx, 'failedBlocks': fails[:20], 'nFailed': len(fails), 'touchWithoutPmLog': found}
json.dump(out, open(f'out/touch-{tag}.json', 'w'), indent=0)
print(tag, 'blocks', len(blocks), 'txs', ntx, 'touching PM without PM log', len(found), 'failed blocks', len(fails))
