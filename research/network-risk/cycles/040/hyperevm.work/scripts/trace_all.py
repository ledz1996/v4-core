"""Fetch the compact trace of every PoolManager log-bearing transaction from replica A and replica B.
A is stored gzipped; for B only the sha256 of the trace string is stored and compared."""
import sys, json, gzip, hashlib, os, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, 'scripts')
from rpc import *
tr = open('scripts/ctrace.js').read()
logs = json.load(open('raw/pmlogs-A.json'))
txs = []; seen = set()
for l in logs:
    h = l['transactionHash']
    if h not in seen: seen.add(h); txs.append(h)
ep = sys.argv[1]
os.makedirs('raw/trace', exist_ok=True)
idx_path = f'raw/trace-index-{ep}.json'
idx = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
def one(h):
    if h in idx: return h, idx[h]
    for i in range(4):
        try:
            r = call(ep, 'debug_traceTransaction', [h, {'tracer': tr, 'timeout': '300s'}], 400)
            break
        except Exception as e:
            err = str(e); r = None; time.sleep(3)
    if not isinstance(r, str): return h, {'error': err[:200]}
    d = hashlib.sha256(r.encode()).hexdigest()
    if ep == 'A':
        with gzip.open(f'raw/trace/{h}.txt.gz', 'wt') as f: f.write(r)
    return h, {'sha256': d, 'len': len(r), 'steps': r.count(' ') + 1}
t = time.time(); n = 0
with ThreadPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 4) as ex:
    for h, v in ex.map(one, txs):
        idx[h] = v; n += 1
        if n % 200 == 0:
            json.dump(idx, open(idx_path, 'w')); print(ep, n, len(txs), round(time.time() - t), flush=True)
json.dump(idx, open(idx_path, 'w'))
print(ep, 'done', len(idx), 'errors', sum(1 for v in idx.values() if 'error' in v), 'steps', sum(v.get('steps', 0) for v in idx.values()))
