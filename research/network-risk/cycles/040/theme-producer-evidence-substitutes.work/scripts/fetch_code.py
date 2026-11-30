"""Fetch eth_getCode (latest) for a list of addresses into raw/code-<chain>/<address>.hex. Read-only, batched, bracketed.
Usage: fetch_code.py <chainId> <url> <address list file>"""
import sys, os, json, hashlib, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc, batch
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cid, url, lst = sys.argv[1], sys.argv[2], sys.argv[3]
d = os.path.join(W, 'raw', 'code-' + cid); os.makedirs(d, exist_ok=True)
addrs = sorted({l.strip().lower() for l in open(lst) if l.strip()})
todo = [a for a in addrs if not os.path.exists(os.path.join(d, a + '.hex'))]
v0 = rpc(url, 'web3_clientVersion', []); hb = rpc(url, 'eth_getBlockByNumber', ['latest', False])
bs = 20; i = 0; single = False
while i < len(todo):
    ch = todo[i:i + bs]
    try:
        if single: res = [rpc(url, 'eth_getCode', [a, 'latest']) for a in ch]
        else:
            r = batch(url, [('eth_getCode', [a, 'latest']) for a in ch])
            if any('error' in x for x in r): raise RuntimeError(json.dumps([x for x in r if 'error' in x][:1]))
            res = [x['result'] for x in r]
    except Exception as e:
        if not single and bs == 20: bs = 5; continue
        if not single: single = True; continue
        print('fail', ch[0], str(e)[:200]); time.sleep(3); continue
    for a, c in zip(ch, res): open(os.path.join(d, a + '.hex'), 'w').write(c)
    i += len(ch)
v1 = rpc(url, 'web3_clientVersion', [])
meta = {'chainId': cid, 'url': url, 'before': v0, 'after': v1, 'block': int(hb['number'], 16), 'blockHash': hb['hash'], 'addresses': len(addrs), 'fetchedNow': len(todo)}
json.dump(meta, open(os.path.join(W, 'raw', 'code-%s.meta.json' % cid), 'w'), indent=1); print(meta)
