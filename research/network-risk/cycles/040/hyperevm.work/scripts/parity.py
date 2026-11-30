"""Deployed code against the build artifact of this checkout, nonce, balance, and the answers of the endpoints to the methods that
tell the producer's RPC software from a replica."""
import sys, json, hashlib
sys.path.insert(0, 'scripts')
from rpc import *
a = json.load(open('../../../../../out/PoolManager.sol/PoolManager.json'))
db = a['deployedBytecode']; code = bytearray(bytes.fromhex(db['object'][2:]))
addr = bytes.fromhex(PM[2:]).rjust(32, b'\0')
for k, lst in db.get('immutableReferences', {}).items():
    for r in lst: code[r['start']:r['start'] + r['length']] = addr
out = {}
for name, ep in (('official', 'O'), ('replicaA', 'A'), ('replicaB', 'B'), ('hypurrscan', 'https://rpc.hypurrscan.io'), ('stakely', 'https://hyperliquid-json-rpc.stakely.io')):
    on = bytes.fromhex(call(ep, 'eth_getCode', [PM, 'latest'])[2:])
    def tryc(m, p):
        try: r = call(ep, m, p); return 'ok' if not isinstance(r, list) else f'list of {len(r)}'
        except Exception as e: return str(e)[:70]
    out[name] = {'client': call(ep, 'web3_clientVersion', []), 'head': int(call(ep, 'eth_blockNumber', []), 16), 'codeLen': len(on), 'sha256': hashlib.sha256(on).hexdigest()[:16],
                 'equalsArtifact': bytes(code) == on, 'nonce': call(ep, 'eth_getTransactionCount', [PM, 'latest']), 'balance': int(call(ep, 'eth_getBalance', [PM, 'latest']), 16),
                 'eth_getProof': tryc('eth_getProof', [PM, ['0x0'], 'latest']), 'eth_getSystemTxsByBlockNumber': tryc('eth_getSystemTxsByBlockNumber', [hex(PIN)])}
json.dump(out, open('out/parity.json', 'w'), indent=1); print(json.dumps(out, indent=1))
