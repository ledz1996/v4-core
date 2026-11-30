"""H2, second method: does the runtime sit at any PoolManager address of another network (or at the second MegaETH deployment) on the
five single-build networks? eth_getCode of each of the distinct PoolManager addresses of networks.json. Read-only."""
import sys, os, json, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
N = json.load(open('/home/user/v4-core/research/network-risk/state/networks.json'))['networks']
rt = bytes.fromhex(json.load(open('/home/user/v4-core/research/network-risk/build/PoolManager.json'))['runtime'])
mask = lambda c: c[:13606] + b'\0' * 32 + c[13638:]
addrs = sorted({n['poolManager'].lower() for n in N} | {'0x58dd83c317b03e6ebd72c3e912adf60a8e97aa95'})
EP = {4326: 'https://mainnet.megaeth.com/rpc', 999: 'https://rpc.hyperlend.finance/archive', 4217: 'https://rpc.mainnet.tempo.xyz', 5042: 'https://rpc.mainnet.arc.io', 99901: 'https://rpc.elysium.kinetiq.xyz'}
own = {n['chainId']: n['poolManager'].lower() for n in N}
out = {}
for cid, url in EP.items():
    v = rpc(url, 'web3_clientVersion', []); hb = rpc(url, 'eth_getBlockByNumber', ['latest', False])
    rec = {'url': url, 'client': v, 'block': int(hb['number'], 16), 'blockHash': hb['hash'], 'codes': {}}
    for a in addrs:
        c = bytes.fromhex(rpc(url, 'eth_getCode', [a, 'latest'])[2:])
        rec['codes'][a] = {'len': len(c), 'sameRuntimeModuloImmutable': len(c) == len(rt) and mask(c) == mask(rt), 'own': a == own[cid]}
    out[cid] = rec
    print(cid, v, {a[:10]: (x['len'], x['sameRuntimeModuloImmutable']) for a, x in rec['codes'].items() if x['len']})
json.dump(out, open(sys.argv[1], 'w'), indent=1)
