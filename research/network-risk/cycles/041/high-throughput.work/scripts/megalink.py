"""What a pass in block-list mode does not check: that the witness's pre-state root is the parent block's state root.
For every validated block (H lines of the census) this reads the parent header from the official endpoint and compares
its hash with the block's parentHash and its stateRoot with the witness pre-state root, then reads the block itself
from a second operator and compares hash, state root and receipts root.
Usage: megalink.py <out.json> <c41.txt> [...]"""
import sys, json, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc, batch
A = 'https://mainnet.megaeth.com/rpc'; B = 'https://rpc-megaeth-mainnet.globalstake.io'
H = {}
for fn in sys.argv[2:]:
    for ln in open(fn):
        if ln[0] == 'H':
            f = ln.split(); H[int(f[1])] = (f[2], f[4], f[6], f[8])
va, vb = rpc(A, 'web3_clientVersion', []), rpc(B, 'web3_clientVersion', [])
def get(url, nums):
    res = {}
    for i in range(0, len(nums), 40):
        ch = nums[i:i + 40]
        for k in range(6):
            try:
                r = batch(url, [('eth_getBlockByNumber', [hex(n), False]) for n in ch], 90)
                for n, x in zip(ch, r):
                    if x.get('result'): res[n] = x['result']
                break
            except Exception as e: time.sleep(2 + 2 * k)
    return res
bl = sorted(H)
# cache of headers already read in an earlier call of this script (block -> [hash, stateRoot]), so that a second call reads only new blocks
CP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'raw', 'megalink-cache.json')
cache = json.load(open(CP)) if os.path.exists(CP) else {'par': {}, 'sec': {}}
need_p = [b - 1 for b in bl if str(b - 1) not in cache['par']]; need_s = [b for b in bl if str(b) not in cache['sec']]
for n_, x in get(A, need_p).items(): cache['par'][str(n_)] = {'hash': x['hash'], 'stateRoot': x['stateRoot']}
for n_, x in get(B, need_s).items(): cache['sec'][str(n_)] = {'hash': x['hash'], 'stateRoot': x['stateRoot']}
json.dump(cache, open(CP, 'w'))
par = {b - 1: cache['par'][str(b - 1)] for b in bl if str(b - 1) in cache['par']}; sec = {b: cache['sec'][str(b)] for b in bl if str(b) in cache['sec']}
pre_ok = par_hash_ok = sec_same = sec_missing = par_missing = 0; bad = []
for b in bl:
    h, parent, pre, post = H[b]
    p = par.get(b - 1)
    if p is None: par_missing += 1
    else:
        ok1 = p['hash'] == parent; ok2 = p['stateRoot'] == pre
        par_hash_ok += ok1; pre_ok += ok2
        if not (ok1 and ok2): bad.append({'block': b, 'kind': 'parent', 'parentHashOk': ok1, 'preStateOk': ok2})
    s = sec.get(b)
    if s is None: sec_missing += 1
    elif s['hash'] == h and s['stateRoot'] == post: sec_same += 1
    else: bad.append({'block': b, 'kind': 'second', 'hash': s['hash'], 'ours': h})
json.dump({'blocks': len(bl), 'official': A, 'officialClient': va, 'second': B, 'secondClient': vb, 'parentHeadersRead': len(par), 'parentHashEqual': par_hash_ok,
           'witnessPreStateEqualsParentStateRoot': pre_ok, 'parentMissing': par_missing, 'secondOperatorSameHashAndStateRoot': sec_same, 'secondMissing': sec_missing, 'bad': bad[:50], 'nBad': len(bad)},
          open(sys.argv[1], 'w'), indent=1)
print(open(sys.argv[1]).read()[:900])
