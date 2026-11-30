"""Raw pool state of pool 0x3783b51e... on Monad at one fixed block, read with eth_getStorageAt from two endpoints
(eth_getProof is not served on Monad, so the words cannot be tied to the state root by proof; the two endpoints must agree).
Slots: PoolManager._pools is slot 6 (src/PoolManager.sol:93, after ERC6909 and ProtocolFees/Owned storage; checked on chain by
reading a non-zero slot0), Pool.State layout src/libraries/Pool.sol:83-91."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
from rpc40 import R, EP, PM, W
from evm import keccak
BLOCK = json.load(open(os.path.join(W, 'raw', 'raw0.json')))['block']
POOL = bytes.fromhex('3783b51e33900eb366a9e8473c76cda441e7170d2e5d96927f30c16a7add93aa')
KEY = {'currency0': 0, 'currency1': 0xee8c0e9f1bffb4eb878d8f15f368a02a35481242, 'fee': 500, 'tickSpacing': 1, 'hooks': 0}
M = (1 << 256) - 1
def w(x): return (x & M).to_bytes(32, 'big')
assert keccak(w(KEY['currency0']) + w(KEY['currency1']) + w(KEY['fee']) + w(KEY['tickSpacing']) + w(0)) == POOL
base = int.from_bytes(keccak(POOL + w(6)), 'big')
def get(slot, eps=('official', 'monadinfra')):
    vals = {n: int(R(EP[n], 'eth_getStorageAt', [PM, hex(slot), hex(BLOCK)]), 16) for n in eps}
    assert len(set(vals.values())) == 1, ('endpoints differ', hex(slot), vals)
    return vals[eps[0]]
out = {'block': BLOCK, 'pool': '0x' + POOL.hex(), 'key': {k: hex(v) if k.startswith('c') else v for k, v in KEY.items()}, 'base': hex(base), 'slots': {}}
cv = {n: R(EP[n], 'web3_clientVersion', []) for n in ('official', 'monadinfra')}
def rd(slot, name):
    v = get(slot); out['slots'][hex(slot)] = {'v': hex(v), 'name': name}; return v
s0 = rd(base, 'slot0'); fg0 = rd(base + 1, 'fg0'); fg1 = rd(base + 2, 'fg1'); L = rd(base + 3, 'liquidity')
price = s0 & ((1 << 160) - 1); tick = (s0 >> 160) & 0xffffff
if tick >> 23: tick -= 1 << 24
out.update(price=price, tick=tick, lpFee=(s0 >> 208) & 0xffffff, protoFee=(s0 >> 184) & 0xffffff, L=L, fg0=fg0, fg1=fg1, bitmap={}, ticks={})
wp = tick >> 8
for d in (-1, 0, 1):
    wpos = wp + d
    bs = int.from_bytes(keccak(w(wpos) + w(base + 5)), 'big')
    v = rd(bs, 'bitmap[%d]' % wpos); out['bitmap'][str(wpos)] = hex(v)
    for bit in range(256):
        if v >> bit & 1:
            t = (wpos * 256 + bit) * KEY['tickSpacing']
            ts = int.from_bytes(keccak(w(t) + w(base + 4)), 'big')
            a = rd(ts, 'tick[%d].liq' % t); b = rd(ts + 1, 'tick[%d].fgo0' % t); c = rd(ts + 2, 'tick[%d].fgo1' % t)
            net = a >> 128
            if net >> 127: net -= 1 << 128
            out['ticks'][str(t)] = [net, b, c, a & ((1 << 128) - 1)]
out['clientVersionBefore'] = cv; out['clientVersionAfter'] = {n: R(EP[n], 'web3_clientVersion', []) for n in ('official', 'monadinfra')}
# balances the pool manager holds for the two currencies (context only)
out['pmNativeBalance'] = int(R(EP['official'], 'eth_getBalance', [PM, hex(BLOCK)]), 16)
out['pmCurrency1Balance'] = int(R(EP['official'], 'eth_call', [{'to': hex(KEY['currency1']), 'data': '0x70a08231' + w(int(PM, 16)).hex()}, hex(BLOCK)]), 16)
json.dump(out, open(os.path.join(W, 'raw', 'pool-3783-state.json'), 'w'), indent=1)
print({k: v for k, v in out.items() if k not in ('slots',)}, len(out['slots']))
