#!/usr/bin/env python3
# R3: every PoolManager Donate, Swap and ModifyLiquidity log of a block range, read in chunks of 100 blocks.
# usage: r3_scan.py <provider> <from> <to> <out.json>
import sys, json, hashlib, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, '.')
import rpc
PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'
DON = '0x29ef05caaff9404b7cb6d1c0e9bbae9eaa7ab2541feba1a9c4248594c08156cb'
SWP = '0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
MOD = '0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec'
BIGPOOL = '0xe61e66129b20fb39c91c4628ae4d32a4eda6f4732addeea15eed5d9144510e8e'
Q96 = 1 << 96
def words(d): d = d[2:]; return [int(d[i:i+64], 16) for i in range(0, len(d), 64)]
def s256(x): return x - (1 << 256) if x >> 255 else x
def classify(logs, acc):
    for l in logs:
        if l['address'].lower() != PM: acc['foreign'] += 1; continue
        t0 = l['topics'][0]; w = words(l['data'])
        key = {'block': int(l['blockNumber'], 16), 'tx': l['transactionHash'], 'logIndex': int(l['logIndex'], 16), 'pool': l['topics'][1]}
        if t0 == DON:
            acc['donate'].append(dict(key, amount0=str(w[0]), amount1=str(w[1])))
        elif t0 == SWP:
            acc['nSwap'] += 1
            if w[3] >= Q96: acc['bigSwap'].append(dict(key, liquidity=str(w[3]), amount0=str(s256(w[0])), amount1=str(s256(w[1])), sqrtPrice=str(w[2]), tick=s256(w[4]), fee=w[5]))
            if l['topics'][1] == BIGPOOL: acc['poolSwap'].append(dict(key, liquidity=str(w[3]), amount0=str(s256(w[0])), amount1=str(s256(w[1])), sqrtPrice=str(w[2]), tick=s256(w[4]), fee=w[5]))
        elif t0 == MOD:
            acc['nMod'] += 1
            d = s256(w[2])
            if abs(d) >= Q96: acc['bigMod'].append(dict(key, tickLower=s256(w[0]), tickUpper=s256(w[1]), liquidityDelta=str(d), sender=l['topics'][2]))
            if l['topics'][1] == BIGPOOL: acc['poolMod'].append(dict(key, tickLower=s256(w[0]), tickUpper=s256(w[1]), liquidityDelta=str(d), sender=l['topics'][2]))
def new_acc(): return {'foreign': 0, 'donate': [], 'nSwap': 0, 'bigSwap': [], 'poolSwap': [], 'nMod': 0, 'bigMod': [], 'poolMod': []}
def digest(logs):
    h = hashlib.sha256()
    for l in sorted(logs, key=lambda l: (int(l['blockNumber'], 16), int(l['logIndex'], 16))):
        h.update(json.dumps([l['blockNumber'], l['blockHash'], l['transactionHash'], l['logIndex'], l['topics'], l['data']]).encode())
    return h.hexdigest()[:16]
def fetch(ep, chunks):
    reqs = [('eth_getLogs', [{'address': PM, 'topics': [[DON, SWP, MOD]], 'fromBlock': hex(a), 'toBlock': hex(b)}]) for a, b in chunks]
    for attempt in range(12):
        r = rpc.batch(ep, reqs, timeout=90, retries=1)
        if r is not None and len(r) == len(reqs) and all('result' in x for x in r): return [x['result'] for x in r]
        time.sleep(2 + 2 * attempt)
    raise SystemExit(f'failed chunk batch {chunks[0]} on {ep}: {str(r)[:300]}')
def scan(ep, lo, hi, per_batch=20, workers=4):
    chunks = [(a, min(a + 99, hi)) for a in range(lo, hi + 1, 100)]
    batches = [chunks[i:i+per_batch] for i in range(0, len(chunks), per_batch)]
    acc = new_acc(); digs = {}
    with ThreadPoolExecutor(workers) as ex:
        for bt, res in zip(batches, ex.map(lambda b: fetch(ep, b), batches)):
            for (a, b), logs in zip(bt, res):
                for l in logs:
                    assert a <= int(l['blockNumber'], 16) <= b
                classify(logs, acc); digs[a] = digest(logs)
    return chunks, acc, digs
if __name__ == '__main__':
    ep, lo, hi, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    t = time.time(); chunks, acc, digs = scan(ep, lo, hi)
    res = {'provider': rpc.EP[ep], 'clientVersion': rpc.call(ep, 'web3_clientVersion', []).get('result'), 'from': lo, 'to': hi, 'chunks': len(chunks),
           'swapLogs': acc['nSwap'], 'modifyLiquidityLogs': acc['nMod'], 'donateLogs': len(acc['donate']), 'donate': acc['donate'],
           'swapsWithLiquidityAtLeast2^96': acc['bigSwap'], 'modifyLiquidityAtLeast2^96': acc['bigMod'], 'bigPoolSwaps': acc['poolSwap'], 'bigPoolModifies': acc['poolMod'],
           'foreignAddressLogs': acc['foreign'], 'chunkDigests': digs, 'seconds': round(time.time() - t)}
    json.dump(res, open(out, 'w'))
    print(ep, 'chunks', len(chunks), 'swap', acc['nSwap'], 'modify', acc['nMod'], 'donate', len(acc['donate']), 'bigSwap', len(acc['bigSwap']), 'bigMod', len(acc['bigMod']),
          'poolSwaps', len(acc['poolSwap']), 'poolMods', len(acc['poolMod']), 'allDigest', hashlib.sha256(json.dumps(digs, sort_keys=True).encode()).hexdigest()[:16], 'sec', res['seconds'])
