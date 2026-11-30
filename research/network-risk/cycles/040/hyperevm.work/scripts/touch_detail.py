"""Receipt status and log count of the transactions that enter the PoolManager without a PoolManager log (out/touch-pm.json), and the
compact traces of the successful ones found by known_touch.py (raw/trace-extra)."""
import sys, json, gzip, hashlib, os
sys.path.insert(0, 'scripts')
from rpc import *
tr = open('scripts/ctrace.js').read()
os.makedirs('raw/trace-extra', exist_ok=True)
out = []
for x in json.load(open('out/touch-pm.json'))['touchWithoutPmLog']:
    h = x['tx']; r = call('A', 'eth_getTransactionReceipt', [h]); t = call('A', 'eth_getTransactionByHash', [h])
    out.append({'tx': h, 'block': int(r['blockNumber'], 16), 'index': int(r['transactionIndex'], 16), 'status': r['status'], 'logs': len(r['logs']), 'to': t['to'], 'enters': x['enters']})
json.dump(out, open('out/touch-pm-detail.json', 'w'), indent=0)
print(len(out), 'failed', sum(1 for r in out if r['status'] == '0x0'), 'with logs', sum(1 for r in out if r['logs']))
if os.path.exists('out/known-touch.json'):
    for d in json.load(open('out/known-touch.json'))['enterPoolManager']:
        if d['status'] != '0x1': continue
        a = call('A', 'debug_traceTransaction', [d['tx'], {'tracer': tr, 'timeout': '300s'}], 300); b = call('B', 'debug_traceTransaction', [d['tx'], {'tracer': tr, 'timeout': '300s'}], 300)
        with gzip.open(f'raw/trace-extra/{d["tx"]}.txt.gz', 'wt') as f: f.write(a)
        print(d['tx'], 'equal on both replicas', a == b, hashlib.sha256(a.encode()).hexdigest()[:16])
