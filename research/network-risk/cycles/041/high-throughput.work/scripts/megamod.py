"""Every ModifyLiquidity log of the MegaETH PoolManager from block 0 to a given block (read-only eth_getLogs with a topic
filter, contiguous 20,000 block chunks): the largest absolute liquidity change and every change of 2^96 or more.
Usage: megamod.py <to block> <out.json>"""
import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
U = 'https://mainnet.megaeth.com/rpc'; PM = '0xacb7e78fa05d562e0a5d3089ec896d57d057d38e'
MOD = '0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec'
to = int(sys.argv[1]); b = 7000000; n = 0; big = []; mx = 0; chunks = 0; byL = []
while b <= to:
    e = min(to, b + 19999)
    r = rpc(U, 'eth_getLogs', [{'address': PM, 'topics': [MOD], 'fromBlock': hex(b), 'toBlock': hex(e)}], 120, 4); chunks += 1
    for l in r:
        d = bytes.fromhex(l['data'][2:]); ld = int.from_bytes(d[64:96], 'big'); ld = ld - (1 << 256) if ld >> 255 else ld
        s = lambda x: (lambda v: v - (1 << 256) if v >> 255 else v)(int.from_bytes(x, 'big'))
        n += 1; mx = max(mx, abs(ld))
        if abs(ld) >= 1 << 96: big.append({'block': int(l['blockNumber'], 16), 'tx': l['transactionHash'], 'poolId': l['topics'][1], 'tickLower': s(d[0:32]), 'tickUpper': s(d[32:64]), 'liquidityDelta': str(ld)})
    b = e + 1
json.dump({'from': 7000000, 'to': to, 'chunks': chunks, 'modifyLiquidityLogs': n, 'maxAbsLiquidityDeltaLog2': mx.bit_length(), 'atLeast2^96': big}, open(sys.argv[2], 'w'), indent=1)
print(json.dumps({'chunks': chunks, 'logs': n, 'maxLog2': mx.bit_length(), 'big': big})[:1500])
