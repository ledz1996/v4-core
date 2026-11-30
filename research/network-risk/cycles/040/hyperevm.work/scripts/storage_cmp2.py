"""The same 7,983 words read at latest through extsload on two further hl-node RPC operators (client string 'hyperliquid evm Mainnet')
and compared with replica A at the pin. Valid while no PoolManager log exists after the pin (checked on replica A)."""
import sys, json, time
sys.path.insert(0, 'scripts')
from rpc import *
from keccak import keccak256
ref = json.load(open(f'raw/storage-A-{PIN}.json'))
slots = list(ref)
SEL = keccak256(b'extsload(bytes32[])')[:4].hex()
out = {}
for name, url in (('hypurrscan', 'https://rpc.hypurrscan.io'), ('stakely', 'https://hyperliquid-json-rpc.stakely.io')):
    cv = call(url, 'web3_clientVersion', []); head = int(call(url, 'eth_blockNumber', []), 16)
    vals = {}; fails = 0
    for i in range(0, len(slots), 200):
        chunk = slots[i:i + 200]
        data = '0x' + SEL + format(32, '064x') + format(len(chunk), '064x') + ''.join(format(int(s, 16), '064x') for s in chunk)
        try:
            r = call(url, 'eth_call', [{'to': PM, 'data': data}, 'latest'], 180)
            b = bytes.fromhex(r[2:])
            for k, s in enumerate(chunk): vals[s] = hex(int.from_bytes(b[64 + 32 * k: 96 + 32 * k], 'big'))
        except Exception as e:
            fails += 1; last = str(e)[:120]
        time.sleep(0.3)
    json.dump(vals, open(f'raw/storage-{name}-latest.json', 'w'))
    diff = [s for s in vals if vals[s] != ref[s]]
    out[name] = {'url': url, 'client': cv, 'head': head, 'slotsRead': len(vals), 'failedChunks': fails, 'differFromReplicaA': len(diff), 'examples': diff[:5]}
    print(name, out[name], flush=True)
after = call('A', 'eth_getLogs', [{'address': PM, 'fromBlock': hex(PIN + 1), 'toBlock': 'latest'}])
out['pmLogsAfterPinOnReplicaA'] = len(after); out['replicaAHead'] = int(call('A', 'eth_blockNumber', []), 16)
json.dump(out, open('out/storage_cmp2.json', 'w'), indent=1); print(out['pmLogsAfterPinOnReplicaA'], out['replicaAHead'])
