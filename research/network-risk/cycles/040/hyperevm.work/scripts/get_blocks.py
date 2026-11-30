"""Raw headers (with full transactions) and receipts of every block that holds a PoolManager log.
ep O = official endpoint, A/B = replicas. Stored as raw/blocks-<ep>/<number>.json.gz"""
import sys, json, gzip, os, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, 'scripts')
from rpc import *
ep = sys.argv[1]; workers = int(sys.argv[2])
logs = json.load(open('raw/pmlogs-A.json'))
blocks = sorted({int(l['blockNumber'], 16) for l in logs})
os.makedirs(f'raw/blocks-{ep}', exist_ok=True)
def one(b):
    p = f'raw/blocks-{ep}/{b}.json.gz'
    if os.path.exists(p): return 0
    for i in range(8):
        try:
            r = batch(ep, [('eth_getBlockByNumber', [hex(b), True]), ('eth_getBlockReceipts', [hex(b)])])
            if 'result' in r[0] and 'result' in r[1] and r[0]['result'] and r[1]['result'] is not None:
                with gzip.open(p, 'wt') as f: json.dump({'block': r[0]['result'], 'receipts': r[1]['result']}, f)
                return 1
            err = str(r)[:200]
        except Exception as e:
            err = str(e)[:200]
        time.sleep(2 + 2 * i)
    print('FAIL', b, err, flush=True); return -1
t = time.time(); n = 0
with ThreadPoolExecutor(workers) as ex:
    for r in ex.map(one, blocks):
        n += 1
        if n % 200 == 0: print(ep, n, len(blocks), round(time.time() - t), flush=True)
print(ep, 'done', len(os.listdir(f'raw/blocks-{ep}')), 'of', len(blocks))
