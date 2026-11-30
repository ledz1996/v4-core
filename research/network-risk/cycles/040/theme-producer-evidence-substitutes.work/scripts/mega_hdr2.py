"""Compare the block hashes the validator accepted (results.jsonl) with a second MegaETH provider. Read-only.
Usage: mega_hdr2.py <out.json> <second url> <results.jsonl> [more results.jsonl ...] [--only b1,b2,...]"""
import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc, batch
outp, url = sys.argv[1], sys.argv[2]
only = None; files = []
for a in sys.argv[3:]:
    if a.startswith('--only='): only = {int(x) for x in a[7:].split(',')}
    else: files.append(a)
H = {}
for f in files:
    for ln in open(f):
        o = json.loads(ln)
        if o['status'] == 'validated' and (only is None or o['block'] in only): H[o['block']] = o['hash']
v0 = rpc(url, 'web3_clientVersion', [])
bl = sorted(H); same = 0; diff = []; err = 0
for i in range(0, len(bl), 25):
    ch = bl[i:i + 25]
    try:
        r = batch(url, [('eth_getBlockByNumber', [hex(b), False]) for b in ch])
        for b, x in zip(ch, r):
            h = (x.get('result') or {}).get('hash')
            if h == H[b]: same += 1
            elif h is None: err += 1
            else: diff.append([b, H[b], h])
    except Exception as e:
        for b in ch:
            try:
                h = rpc(url, 'eth_getBlockByNumber', [hex(b), False])['hash']
                if h == H[b]: same += 1
                else: diff.append([b, H[b], h])
            except Exception: err += 1
v1 = rpc(url, 'web3_clientVersion', [])
out = {'second': url, 'before': v0, 'after': v1, 'blocks': len(bl), 'sameHash': same, 'different': diff, 'noAnswer': err}
json.dump(out, open(outp, 'w'), indent=1); print(out if len(diff) < 5 else {**out, 'different': diff[:5]})
