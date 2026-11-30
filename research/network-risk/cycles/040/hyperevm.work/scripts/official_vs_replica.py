"""Official endpoint receipts and headers against the replicas' log records and against the surviving log list of the taint replay."""
import json, gzip, os, collections
logsA = json.load(open('raw/pmlogs-A.json')); logsB = json.load(open('raw/pmlogs-B.json'))
info = json.load(open('out/taint-txinfo.json'))
PM = '0x12d4fd9c5dedd00ab8a0bce2cf0167bbf94b6b1f'
byblock = collections.defaultdict(list)
for l in logsA: byblock[int(l['blockNumber'], 16)].append(l)
hashA = {int(l['blockNumber'], 16): l['blockHash'] for l in logsA}; hashB = {int(l['blockNumber'], 16): l['blockHash'] for l in logsB}
res = {'blocks': 0, 'hashEqualOfficialA': 0, 'hashEqualOfficialB': 0, 'pmLogsEqual': 0, 'pmLogs': 0, 'txReplayLogListEqual': 0, 'tx': 0, 'statusOk': 0, 'replayLogs': 0, 'bad': []}
for b in sorted(byblock):
    d = json.load(gzip.open(f'raw/blocks-O/{b}.json.gz', 'rt'))
    res['blocks'] += 1; res['hashEqualOfficialA'] += d['block']['hash'] == hashA[b]; res['hashEqualOfficialB'] += d['block']['hash'] == hashB[b]
    rec = {r['transactionHash']: r for r in d['receipts']}
    off = [(l['transactionHash'], l['topics'], l['data']) for r in d['receipts'] for l in r['logs'] if l['address'] == PM]
    rep = [(l['transactionHash'], l['topics'], l['data']) for l in byblock[b]]
    res['pmLogs'] += len(rep); res['pmLogsEqual'] += len(rep) if off == rep else 0
    if off != rep: res['bad'].append(b)
    for h in sorted({l['transactionHash'] for l in byblock[b]}):
        r = rec.get(h); res['tx'] += 1
        if r is None: res['bad'].append((b, h, 'missing')); continue
        res['statusOk'] += r['status'] == '0x1'
        mine = [(a, t.rjust(64, '0') if t else '') for a, t in info[h]['logs']]
        theirs = [(l['address'], l['topics'][0][2:] if l['topics'] else '') for l in r['logs']]
        res['txReplayLogListEqual'] += mine == theirs; res['replayLogs'] += len(mine)
        if mine != theirs: res['bad'].append((b, h, len(mine), len(theirs)))
res['bad'] = res['bad'][:10]
print(json.dumps(res)); json.dump(res, open('out/official-vs-replica.json', 'w'), indent=1)
