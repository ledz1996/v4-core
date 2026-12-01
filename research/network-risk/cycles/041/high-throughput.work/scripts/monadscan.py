"""All PoolManager logs of one pool on Monad in [from, to], read-only eth_getLogs in contiguous 100 block chunks (the
endpoint's limit). Every chunk is recorded with the endpoint that answered, so a gap shows. A chunk listed in the
environment variable DROP (a from-block) is skipped on purpose to test the gap report.
Usage: monadscan.py <url> <from> <to|finalized> <out.jsonl> [threads]"""
import sys, json, os, threading, queue
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
url, a, to, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
nt = int(sys.argv[5]) if len(sys.argv) > 5 else 6
PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'
POOL = '0xe61e66129b20fb39c91c4628ae4d32a4eda6f4732addeea15eed5d9144510e8e'
ver = rpc(url, 'web3_clientVersion', [])
if to == 'finalized':
    hb = rpc(url, 'eth_getBlockByNumber', ['finalized', False]); b = int(hb['number'], 16); hh = hb['hash']
else:
    b = int(to); hh = rpc(url, 'eth_getBlockByNumber', [hex(b), False])['hash']
drop = {int(x) for x in os.environ.get('DROP', '').split(',') if x}
have = set()
if os.path.exists(out):
    for l in open(out):
        r = json.loads(l)
        if 'from' in r: have.add(r['from'])
q = queue.Queue(); lock = threading.Lock(); f = open(out, 'a')
for s in range(a, b + 1, 100):
    if s not in have and s not in drop: q.put(s)
def work():
    while True:
        try: s = q.get_nowait()
        except queue.Empty: return
        e = min(b, s + 99)
        try:
            r = rpc(url, 'eth_getLogs', [{'address': PM, 'topics': [None, POOL], 'fromBlock': hex(s), 'toBlock': hex(e)}], 60, 6)
        except Exception as ex:
            with lock: f.write(json.dumps({'error': str(ex)[:200], 'chunk': s}) + '\n'); f.flush()
            continue
        with lock:
            f.write(json.dumps({'from': s, 'to': e, 'url': url, 'logs': r}) + '\n'); f.flush()
ts = [threading.Thread(target=work) for _ in range(nt)]
[t.start() for t in ts]; [t.join() for t in ts]
f.close()
have = {}; logs = []
for l in open(out):
    r = json.loads(l)
    if 'from' in r: have[r['from']] = r; 
missing = [s for s in range(a, b + 1, 100) if s not in have]
for s in sorted(have): logs += have[s]['logs']
print(json.dumps({'url': url, 'client': ver, 'from': a, 'to': b, 'toHash': hh, 'chunks': len(have), 'missingChunks': missing[:20], 'nMissing': len(missing), 'logs': len(logs),
                  'byTopic0': {t: sum(1 for l in logs if l['topics'][0] == t) for t in {l['topics'][0] for l in logs}}}))
