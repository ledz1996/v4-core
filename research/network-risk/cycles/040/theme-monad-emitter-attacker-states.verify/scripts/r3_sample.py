#!/usr/bin/env python3
# R3: seeded sample of chunks read again from providers run by other operators, compared by digest with the full scan.
import sys, json, random
sys.path.insert(0, '.')
import rpc, r3_scan as R
full = json.load(open('../out/r3-infra.json'))
lo, hi = full['from'], full['to']
rnd = random.Random(40143)
starts = sorted(set([lo + 100 * rnd.randrange((hi - lo) // 100 + 1) for _ in range(int(sys.argv[2]))] + [lo + 100 * ((126403509 - lo) // 100), lo, lo + 100 * ((hi - lo) // 100)]))
ep = sys.argv[1]; rows = []
for a in starts:
    b = min(a + 99, hi)
    r = rpc.call(ep, 'eth_getLogs', [{'address': R.PM, 'topics': [[R.DON, R.SWP, R.MOD]], 'fromBlock': hex(a), 'toBlock': hex(b)}], timeout=120, retries=4)
    if 'result' not in r: rows.append({'from': a, 'error': str(r.get('error'))[:200]}); continue
    rows.append({'from': a, 'logs': len(r['result']), 'digest': R.digest(r['result']), 'equalsFullScan': R.digest(r['result']) == full['chunkDigests'][str(a)]})
ok = sum(1 for x in rows if x.get('equalsFullScan')); err = sum(1 for x in rows if 'error' in x)
out = {'provider': rpc.EP[ep], 'clientVersion': rpc.call(ep, 'web3_clientVersion', []).get('result'), 'seed': 40143, 'chunksAsked': len(starts), 'equal': ok, 'errors': err, 'different': len(starts) - ok - err, 'rows': rows}
json.dump(out, open(f'../out/r3-sample-{ep}.json', 'w'), indent=1)
print(ep, 'asked', len(starts), 'equal', ok, 'errors', err, 'different', len(starts) - ok - err)
