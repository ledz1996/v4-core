"""H2 outside check: a seeded sample of the scanned 100 block chunks is fetched again from an endpoint other than the one
that answered in the scan (drpc where it answers, else another Monad Foundation endpoint) and the log lists are compared."""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc40 import rpc, EP, PM, W
seed, n = int(sys.argv[1]), int(sys.argv[2])
FN = os.path.join(W, 'raw', 'logs', 'chunks-125426597-126727302.jsonl')
rnd = random.Random(seed); offs = []
with open(FN) as f:
    pos = 0
    for l in f: offs.append(pos); pos += len(l.encode())
pick = sorted(rnd.sample(range(len(offs)), n)); res = {'seed': seed, 'chunks': 0, 'equal': 0, 'logs': 0, 'different': [], 'by': {}, 'errors': 0}
with open(FN, 'rb') as f:
    for i in pick:
        f.seek(offs[i]); r = json.loads(f.readline())
        others = [u for u in (EP['drpc'], EP['monadinfra'], EP['official'], EP['rpc1']) if u != r['url']]
        got = None
        for u in others:
            try: got = rpc(u, 'eth_getLogs', [{'address': PM, 'fromBlock': hex(r['from']), 'toBlock': hex(r['to'])}], timeout=60); by = u; break
            except Exception: continue
        if got is None: res['errors'] += 1; continue
        a = [[int(l['blockNumber'], 16), l['transactionHash'], int(l['logIndex'], 16), l['topics'], l['data']] for l in got]
        res['chunks'] += 1; res['logs'] += len(a); res['by'][by] = res['by'].get(by, 0) + 1
        if a == r['logs']: res['equal'] += 1
        else: res['different'].append({'from': r['from'], 'scan': len(r['logs']), 'second': len(a), 'scanUrl': r['url'], 'secondUrl': by})
json.dump(res, open(os.path.join(W, 'out', 'h2-crosscheck.json'), 'w'), indent=1); print(res)
