"""All PoolManager logs on Monad in [from, to] (read-only, 100 block chunks), reduced to what the monitor needs: every
Donate, every Swap with liquidity of 2^96 or more, every ModifyLiquidity with |liquidityDelta| of 2^96 or more, counts
per event, and the chunk list. Usage: monadall.py <url> <from> <to> <out.json> [threads]"""
import sys, json, os, threading, queue
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
url, a, b, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
nt = int(sys.argv[5]) if len(sys.argv) > 5 else 6
PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'
SWAP = '0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
MOD = '0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec'
DON = '0x29ef05caaff9404b7cb6d1c0e9bbae9eaa7ab2541feba1a9c4248594c08156cb'
ver = rpc(url, 'web3_clientVersion', [])
q = queue.Queue(); lock = threading.Lock(); done = {}; cnt = {}; hits = []; maxL = [0]
for s in range(a, b + 1, 100): q.put(s)
def work():
    while True:
        try: s = q.get_nowait()
        except queue.Empty: return
        e = min(b, s + 99)
        try: r = rpc(url, 'eth_getLogs', [{'address': PM, 'fromBlock': hex(s), 'toBlock': hex(e)}], 60, 6)
        except Exception as ex: continue
        with lock:
            done[s] = len(r)
            for l in r:
                t = l['topics'][0]; cnt[t] = cnt.get(t, 0) + 1
                d = bytes.fromhex(l['data'][2:])
                if t == DON: hits.append({'kind': 'Donate', 'block': int(l['blockNumber'], 16), 'tx': l['transactionHash'], 'id': l['topics'][1]})
                elif t == SWAP:
                    L = int.from_bytes(d[96:128], 'big'); maxL[0] = max(maxL[0], L)
                    if L >= 1 << 96: hits.append({'kind': 'Swap', 'block': int(l['blockNumber'], 16), 'tx': l['transactionHash'], 'id': l['topics'][1], 'liquidity': L})
                elif t == MOD:
                    ld = int.from_bytes(d[64:96], 'big'); ld = ld - (1 << 256) if ld >> 255 else ld
                    if abs(ld) >= 1 << 96: hits.append({'kind': 'ModifyLiquidity', 'block': int(l['blockNumber'], 16), 'tx': l['transactionHash'], 'id': l['topics'][1], 'liquidityDelta': ld})
ts = [threading.Thread(target=work) for _ in range(nt)]
[t.start() for t in ts]; [t.join() for t in ts]
missing = [s for s in range(a, b + 1, 100) if s not in done]
json.dump({'url': url, 'client': ver, 'from': a, 'to': b, 'chunks': len(done), 'missing': missing, 'counts': cnt, 'maxSwapLiquidityLog2': maxL[0].bit_length(), 'hits': hits}, open(out, 'w'), indent=1)
print(json.dumps({'chunks': len(done), 'missing': len(missing), 'counts': cnt, 'maxSwapLiquidityLog2': maxL[0].bit_length(), 'hits': hits})[:1500])
