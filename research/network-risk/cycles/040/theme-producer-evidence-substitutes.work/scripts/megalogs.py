"""All logs of the MegaETH PoolManager from <from> to head (read-only eth_getLogs, adaptive range). Writes the logs in full,
the block list and counts per event. Usage: megalogs.py <url> <pm> <from> <out prefix> [range]"""
import sys, json, hashlib
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from rpc import rpc
url, pm, frm, pre = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
rng = int(sys.argv[5]) if len(sys.argv) > 5 else 20000
v0 = rpc(url, 'web3_clientVersion', [])
headb = rpc(url, 'eth_getBlockByNumber', ['latest', False]); head = int(headb['number'], 16)
logs = []; b = frm; q = 0
while b <= head:
    e = min(head, b + rng - 1)
    try:
        r = rpc(url, 'eth_getLogs', [{'address': pm, 'fromBlock': hex(b), 'toBlock': hex(e)}], 120, 2); q += 1
    except Exception as ex:
        if rng > 1: rng = max(1, rng // 2); continue
        raise
    logs += r; b = e + 1
v1 = rpc(url, 'web3_clientVersion', [])
json.dump(logs, open(pre + '.logs.json', 'w'))
blocks = sorted({int(l['blockNumber'], 16) for l in logs})
open(pre + '.blocks.txt', 'w').write(''.join('%d\n' % x for x in blocks))
by = {}
for l in logs: by[l['topics'][0]] = by.get(l['topics'][0], 0) + 1
json.dump({'url': url, 'pm': pm, 'from': frm, 'head': head, 'headHash': headb['hash'], 'before': v0, 'after': v1, 'queries': q, 'finalRange': rng, 'logs': len(logs), 'blocks': len(blocks), 'byTopic0': by}, open(pre + '.meta.json', 'w'), indent=1)
print(open(pre + '.meta.json').read())
