"""Cycle 41. The bytes the proofs are about: eth_getCode of the Monad PoolManager fetched now from two endpoints, compared
with the block bodies in the dumps (taken by the cycle 33 machinery from the cycle 27 copy of the runtime) and with the
build of this checkout (research/network-risk/build/PoolManager.json).
usage: python3 -I code41.py <out.json> <rawdir> <dump.json> [...]"""
import sys, os, json, hashlib, urllib.request
out = {}; raw = sys.argv[2]
PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'
def rpc(url, m, p):
    req = urllib.request.Request(url, json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': m, 'params': p}).encode(), {'content-type': 'application/json', 'user-agent': 'rpc-client/1.0'})
    with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read()).get('result')
codes = {}
for name, url in (('official', 'https://rpc.monad.xyz'), ('monadinfra', 'https://rpc-mainnet.monadinfra.com')):
    v0 = rpc(url, 'web3_clientVersion', []); blk = rpc(url, 'eth_getBlockByNumber', ['finalized', False])
    c = rpc(url, 'eth_getCode', [PM, blk['number']]); v1 = rpc(url, 'web3_clientVersion', [])
    codes[name] = bytes.fromhex(c[2:])
    out[name] = {'url': url, 'clientVersion': [v0, v1], 'block': int(blk['number'], 16), 'blockHash': blk['hash'], 'codeLen': len(codes[name]), 'codeSha256': hashlib.sha256(codes[name]).hexdigest()}
open(os.path.join(raw, 'pm-runtime-143-cycle41.hex'), 'w').write('0x' + codes['official'].hex())
code = codes['official']
out['twoEndpointsEqual'] = codes['official'] == codes['monadinfra']
c40 = bytes.fromhex(open(os.path.join(raw, 'pm-runtime-143.hex')).read().strip()[2:]); out['equalsCycle40Copy'] = c40 == code
bj = json.load(open('/home/user/v4-core/research/network-risk/build/PoolManager.json'))
bt = bytes.fromhex(bj['runtime'])
diff = [i for i in range(min(len(bt), len(code))) if bt[i] != code[i]]
out['buildOfThisCheckout'] = {'len': len(bt), 'differingBytes': len(diff), 'firstDiff': diff[0] if diff else None, 'lastDiff': diff[-1] if diff else None}
blocks = {}
for f in sys.argv[3:]:
    for b, B in json.load(open(f)).items():
        if 'body' not in B: continue
        s = int(b, 16); body = bytes.fromhex(B['body']); blocks[b] = code[s:s + len(body)] == body and bt[s:s + len(body)] == body
out['blockBodiesEqualOnChainAndInBuild'] = blocks; out['allBlocksEqual'] = all(blocks.values()); out['blocks'] = len(blocks)
json.dump(out, open(sys.argv[1], 'w'), indent=1); print(json.dumps({k: v for k, v in out.items() if k != 'blockBodiesEqualOnChainAndInBuild'}, indent=1))
