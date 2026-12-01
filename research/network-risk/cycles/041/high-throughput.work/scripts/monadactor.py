"""Positions minted to one account by the Monad PositionManager (ERC-721 Transfer from the zero address) in [from, to],
read-only eth_getLogs in 100 block chunks, and the PoolManager logs of each mint transaction.
Usage: monadactor.py <account> <from> <to> <out.json> [threads]"""
import sys, json, os, threading, queue
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
acct, a, b, out = sys.argv[1].lower(), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
nt = int(sys.argv[5]) if len(sys.argv) > 5 else 6
U = 'https://rpc.monad.xyz'; POSM = '0x5b7ec4a94ff9bedb700fb82ab09d5846972f4016'; PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'
TR = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
q = queue.Queue(); lock = threading.Lock(); done = {}; logs = []
for s in range(a, b + 1, 100): q.put(s)
def work():
    while True:
        try: s = q.get_nowait()
        except queue.Empty: return
        try: r = rpc(U, 'eth_getLogs', [{'address': POSM, 'topics': [TR, None, '0x' + '0' * 24 + acct[2:]], 'fromBlock': hex(s), 'toBlock': hex(min(b, s + 99))}], 60, 6)
        except Exception as e: continue
        with lock: done[s] = len(r); logs.extend(r)
ts = [threading.Thread(target=work) for _ in range(nt)]
[t.start() for t in ts]; [t.join() for t in ts]
missing = [s for s in range(a, b + 1, 100) if s not in done]
res = []
for l in sorted(logs, key=lambda l: int(l['blockNumber'], 16)):
    rc = rpc(U, 'eth_getTransactionReceipt', [l['transactionHash']], 60, 4)
    pl = [{'topic0': x['topics'][0][:10], 'poolId': x['topics'][1], 'data': x['data'][:2 + 64 * 4]} for x in rc['logs'] if x['address'].lower() == PM and len(x['topics']) > 1]
    res.append({'block': int(l['blockNumber'], 16), 'tx': l['transactionHash'], 'from': l['topics'][1], 'tokenId': int(l['topics'][3], 16), 'poolManagerLogs': pl})
json.dump({'account': acct, 'from': a, 'to': b, 'chunks': len(done), 'missing': len(missing), 'transfersIn': len(res), 'items': res}, open(out, 'w'), indent=1)
print(json.dumps({'chunks': len(done), 'missing': len(missing), 'transfersIn': len(res)}))
for r in res: print(r['block'], r['tokenId'], r['from'][-8:], [(p['topic0'], p['poolId'][:12]) for p in r['poolManagerLogs']])
