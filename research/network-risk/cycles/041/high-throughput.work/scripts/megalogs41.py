"""Every block with a log of the MegaETH PoolManager from <from> to the head read at start (read-only eth_getLogs in
contiguous chunks). Writes the block list, per block log count, per topic0 count and the list of chunks read, so that
a gap is visible. Usage: megalogs41.py <url> <pm> <from> <out prefix> [range]"""
import sys, json
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from rpc import rpc
url, pm, frm, pre = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
rng = int(sys.argv[5]) if len(sys.argv) > 5 else 20000
v0 = rpc(url, 'web3_clientVersion', [])
headb = rpc(url, 'eth_getBlockByNumber', ['finalized', False]); head = int(headb['number'], 16)
cnt = {}; by = {}; chunks = []; b = frm; q = 0
while b <= head:
    e = min(head, b + rng - 1)
    try:
        r = rpc(url, 'eth_getLogs', [{'address': pm, 'fromBlock': hex(b), 'toBlock': hex(e)}], 120, 3); q += 1
    except Exception as ex:
        if rng > 1: rng = max(1, rng // 2); continue
        raise
    for l in r:
        n = int(l['blockNumber'], 16); cnt[n] = cnt.get(n, 0) + 1
        by[l['topics'][0]] = by.get(l['topics'][0], 0) + 1
    chunks.append([b, e, len(r)]); b = e + 1
    if q % 100 == 0: print(q, e, len(cnt), flush=True)
v1 = rpc(url, 'web3_clientVersion', [])
blocks = sorted(cnt)
open(pre + '.blocks.txt', 'w').write(''.join('%d\n' % x for x in blocks))
json.dump({'url': url, 'pm': pm, 'from': frm, 'head': head, 'headTag': 'finalized', 'headHash': headb['hash'], 'before': v0, 'after': v1, 'queries': q,
           'finalRange': rng, 'logs': sum(cnt.values()), 'blocks': len(blocks), 'byTopic0': by, 'chunks': chunks}, open(pre + '.meta.json', 'w'))
print('done', head, len(blocks), sum(cnt.values()), by)
