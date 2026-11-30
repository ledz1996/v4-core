"""H2 from the raw logs: Donate events, Swap events and ModifyLiquidity events whose liquidity could give a product of 2^256
with a price difference (liquidity >= 2^96 is necessary because a price difference is below 2^160), and the list of swap
transactions to classify as exact input or exact output."""
import sys, os, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
from evm import keccak
from rpc40 import W
T = {n: '0x' + keccak(s.encode()).hex() for n, s in {
    'Donate': 'Donate(bytes32,address,uint256,uint256)', 'Swap': 'Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)',
    'ModifyLiquidity': 'ModifyLiquidity(bytes32,address,int24,int24,int256,bytes32)', 'Initialize': 'Initialize(bytes32,address,address,uint24,int24,address,uint160,int24)',
    'Transfer': 'Transfer(address,address,address,uint256,uint256)'}.items()}
TN = {v: k for k, v in T.items()}
FN = os.path.join(W, 'raw', 'logs', 'chunks-125426597-126727302.jsonl')
A, B = 125426597, 126727302
have = {}; cnt = collections.Counter(); don = []; bigswap = []; bigmod = []; maxL = 0; maxLd = 0; maxprod = 0; swaps = []; urls = collections.Counter()
for l in open(FN):
    r = json.loads(l)
    if r['from'] in have: continue
    have[r['from']] = len(r['logs']); urls[r['url']] += 1
    for b, tx, i, tp, data in r['logs']:
        n = TN.get(tp[0], 'other'); cnt[n] += 1
        d = bytes.fromhex(data[2:])
        if n == 'Donate': don.append({'block': b, 'tx': tx, 'id': tp[1], 'amount0': int.from_bytes(d[:32], 'big'), 'amount1': int.from_bytes(d[32:64], 'big')})
        elif n == 'Swap':
            L = int.from_bytes(d[96:128], 'big'); sq = int.from_bytes(d[64:96], 'big'); maxL = max(maxL, L); maxprod = max(maxprod, L * sq)
            if L >= 1 << 96: bigswap.append({'block': b, 'tx': tx, 'L': L})
            swaps.append((b, tx, i, tp[1]))
        elif n == 'ModifyLiquidity':
            ld = int.from_bytes(d[64:96], 'big'); ld = ld - (1 << 256) if ld >> 255 else ld; maxLd = max(maxLd, abs(ld))
            if abs(ld) >= 1 << 96: bigmod.append({'block': b, 'tx': tx, 'liquidityDelta': ld})
missing = [a for a in range(A, B + 1, 100) if a not in have]
out = {'from': A, 'to': B, 'chunks': len(have), 'missingChunks': len(missing), 'answeredBy': urls, 'counts': cnt, 'donates': don, 'swapsWithLiquidityAbove2^96': bigswap,
       'modifyLiquidityAbove2^96': bigmod, 'maxSwapLiquidityLog2': maxL.bit_length(), 'maxLiquidityDeltaLog2': maxLd.bit_length(),
       'maxLog2LiquidityTimesSqrtPrice': maxprod.bit_length(), 'swapTxs': len({t for _, t, _, _ in swaps})}
json.dump(out, open(os.path.join(W, 'out', 'h2-logs.json'), 'w'), indent=1)
json.dump(swaps, open(os.path.join(W, 'out', 'h2-swaps.json'), 'w'))
print(json.dumps({k: v for k, v in out.items()}, indent=0)[:2500])
