"""H2 raw material: every PoolManager log on Monad from <from> to <to>, in 100 block chunks (the endpoints' limit), over
several endpoints in parallel. Each chunk is appended to raw/logs/<from>.jsonl with the endpoint that answered. Resumable.
Usage: python3 -I scan40.py <from> <to> <threads>"""
import sys, os, json, time, threading
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc40 import rpc, EP, PM, W
A, B, NT = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
OD = os.path.join(W, 'raw', 'logs'); os.makedirs(OD, exist_ok=True)
FN = os.path.join(OD, 'chunks-%d-%d.jsonl' % (A, B))
done = set()
if os.path.exists(FN):
    for l in open(FN):
        try: done.add(json.loads(l)['from'])
        except Exception: pass
URLS = [EP['official'], EP['rpc1'], EP['monadinfra']]
lk = threading.Lock(); fh = open(FN, 'a'); cnt = [0, 0]
def one(a):
    b = min(a + 99, B); last = None
    for k in range(12):
        u = URLS[(a // 100 + k) % len(URLS)]
        try:
            r = rpc(u, 'eth_getLogs', [{'address': PM, 'fromBlock': hex(a), 'toBlock': hex(b)}], timeout=60)
            rec = {'from': a, 'to': b, 'url': u, 'logs': [[int(l['blockNumber'], 16), l['transactionHash'], int(l['logIndex'], 16), l['topics'], l['data']] for l in r]}
            with lk:
                fh.write(json.dumps(rec) + '\n'); cnt[0] += 1; cnt[1] += len(r)
                if cnt[0] % 500 == 0: fh.flush(); print(time.strftime('%H:%M:%S'), cnt, a, flush=True)
            return
        except Exception as e:
            last = e; time.sleep(1.0 + k)
    print('FAILED', a, str(last)[:200], flush=True)
cv0 = {u: rpc(u, 'web3_clientVersion', []) for u in URLS}
todo = [a for a in range(A, B + 1, 100) if a not in done]
print('chunks to do', len(todo), 'have', len(done), cv0, flush=True)
with ThreadPoolExecutor(NT) as ex: list(ex.map(one, todo))
fh.close()
cv1 = {u: rpc(u, 'web3_clientVersion', []) for u in URLS}
json.dump({'from': A, 'to': B, 'clientVersionBefore': cv0, 'clientVersionAfter': cv1, 'chunksThisRun': cnt[0], 'logsThisRun': cnt[1], 't': time.time()}, open(FN + '.meta-%d.json' % int(time.time()), 'w'))
print('done', cnt)
