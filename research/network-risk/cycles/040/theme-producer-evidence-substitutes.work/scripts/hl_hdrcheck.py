"""The replica lists system transactions in the block body and the official endpoint does not, so the transaction count is
reported separately and is not part of the comparison.
Compare the header fields the replicas served for traced blocks with the official HyperEVM endpoint. Read-only.
Blocks: every block named on the command line (--must=) plus a seeded random sample of the traced blocks.
Usage: hl_hdrcheck.py <out.json> <seed> <sample size> <state.json> [state.json ...] [--must=b1,b2]"""
import sys, os, json, random, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc, batch
OFF = 'https://rpc.hyperliquid.xyz/evm'
outp, seed, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
must = set(); H = {}
for a in sys.argv[4:]:
    if a.startswith('--must='): must = {int(x) for x in a[7:].split(',') if x}
    else: H.update({int(k): v for k, v in json.load(open(a))['hdr'].items()})
rnd = random.Random(seed)
pick = sorted(set(rnd.sample(sorted(H), min(n, len(H)))) | (must & set(H)))
v0 = rpc(OFF, 'web3_clientVersion', [])
same = 0; diff = []; noans = 0; txc = 0
for i in range(0, len(pick), 10):
    ch = pick[i:i + 10]
    for attempt in range(5):
        try:
            r = batch(OFF, [('eth_getBlockByNumber', [hex(b), False]) for b in ch]); break
        except Exception as e:
            r = None; time.sleep(4 * (attempt + 1))
    if r is None: noans += len(ch); continue
    for b, x in zip(ch, r):
        o = x.get('result')
        if not o: noans += 1; continue
        mine = H[b]
        if o['hash'] == mine[0] and o['receiptsRoot'] == mine[1] and o['gasUsed'] == mine[2]:
            same += 1
            if len(o['transactions']) != mine[3]: txc += 1
        else: diff.append([b, mine, [o['hash'], o['receiptsRoot'], o['gasUsed'], len(o['transactions'])]])
    time.sleep(0.7)
v1 = rpc(OFF, 'web3_clientVersion', [])
out = {'official': OFF, 'before': v0, 'after': v1, 'seed': seed, 'tracedBlocks': len(H), 'checked': len(pick), 'mustBlocks': sorted(must & set(H)), 'sameHashReceiptsRootGasUsed': same, 'ofWhichReplicaListsMoreTransactions': txc, 'different': diff[:20], 'differentCount': len(diff), 'noAnswer': noans}
json.dump(out, open(outp, 'w'), indent=1); print({k: v for k, v in out.items() if k != 'different'}, diff[:2])
