"""Raw material: client versions, one fixed block header from each endpoint, the PoolManager runtime at that block."""
import sys, os, json, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc40 import R, EP, PM, W
out = {'clientVersion': {}, 'header': {}, 'code': {}, 'proof': {}}
for n, u in EP.items():
    try: out['clientVersion'][n] = R(u, 'web3_clientVersion', [], tries=2)
    except Exception as e: out['clientVersion'][n] = 'ERR ' + str(e)[:150]
head = int(R(EP['official'], 'eth_blockNumber', []), 16) - 200
out['block'] = head
for n, u in EP.items():
    try:
        h = R(u, 'eth_getBlockByNumber', [hex(head), False], tries=2)
        out['header'][n] = {k: h[k] for k in ('number', 'hash', 'stateRoot', 'receiptsRoot', 'parentHash', 'timestamp')}
        c = R(u, 'eth_getCode', [PM, hex(head)], tries=2)
        b = bytes.fromhex(c[2:]); out['code'][n] = {'len': len(b), 'sha256': hashlib.sha256(b).hexdigest()}
        if n == 'official': open(os.path.join(W, 'raw', 'pm-runtime-143.hex'), 'w').write(c)
    except Exception as e: out['header'].setdefault(n, 'ERR ' + str(e)[:150])
    try:
        p = R(u, 'eth_getProof', [PM, ['0x0'], hex(head)], tries=1)
        out['proof'][n] = {'accountProofNodes': len(p.get('accountProof', [])), 'storageHash': p.get('storageHash')}
    except Exception as e: out['proof'][n] = 'ERR ' + str(e)[:200]
json.dump(out, open(os.path.join(W, 'raw', 'raw0.json'), 'w'), indent=1); print(json.dumps(out, indent=1))
