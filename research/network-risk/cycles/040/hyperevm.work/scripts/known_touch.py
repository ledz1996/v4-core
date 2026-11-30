"""Do the transactions listed by known_contracts.py enter the PoolManager? Enter/exit-only tracer per transaction.
All transactions of the low-volume contracts, and a seeded sample of 1,000 per high-volume contract (more than 5,000 such transactions)."""
import sys, json, random, time, collections
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, 'scripts')
from rpc import *
K = json.load(open('out/known-contracts.json'))
big = {a for a, n in K['byAddress'] if n > 5000}
random.seed(40)
full = sorted(h for h, al in K['txWithoutPmLog'].items() if not set(al) <= big)
samp = {}
for a in sorted(big):
    cand = sorted(h for h, al in K['txWithoutPmLog'].items() if a in al and set(al) <= big)
    samp[a] = random.sample(cand, min(1000, len(cand)))
jobs = full + [h for a in sorted(samp) for h in samp[a]]
jobs = list(dict.fromkeys(jobs))
TR = "{n:0, enter:function(f){ if (toHex(f.getTo()) == '%s') this.n++; }, exit:function(r){}, fault:function(l,d){}, result:function(ctx,db){ return {n:this.n, top: toHex(ctx.to) == '%s'}; }}" % (PM, PM)
def one(a):
    i, h = a; ep = 'AB'[i % 2]
    for k in range(5):
        try:
            r = call(ep, 'debug_traceTransaction', [h, {'tracer': TR, 'timeout': '60s'}], 120)
            return h, r
        except Exception as e:
            err = str(e)[:120]; time.sleep(2 + 2 * k)
    return h, err
touch = []; fails = []; t = time.time()
with ThreadPoolExecutor(8) as ex:
    for i, (h, r) in enumerate(ex.map(one, list(enumerate(jobs)))):
        if isinstance(r, str): fails.append((h, r)); continue
        if r['n'] or r['top']: touch.append(h)
        if i % 1000 == 0: print(i, len(jobs), len(touch), len(fails), round(time.time() - t), flush=True)
det = []
for h in touch:
    r = call('A', 'eth_getTransactionReceipt', [h])
    det.append({'tx': h, 'block': int(r['blockNumber'], 16), 'index': int(r['transactionIndex'], 16), 'status': r['status'], 'logs': len(r['logs'])})
out = {'fullyTraced': len(full), 'sampledPerBigContract': {a: len(s) for a, s in samp.items()}, 'bigContractTotals': {a: n for a, n in K['byAddress'] if a in big},
       'traced': len(jobs), 'failed': len(fails), 'enterPoolManager': det}
json.dump(out, open('out/known-touch.json', 'w'), indent=0)
print('traced', len(jobs), 'enter PM', len(det), 'successful', sum(1 for d in det if d['status'] == '0x1'), 'failed traces', len(fails))
