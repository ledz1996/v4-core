"""Run the taint replay over every traced PoolManager transaction in mined order and classify word versions.
Usage: analyze.py [out-prefix]   (FAULT env plants a fault in taint.py; DROP_TX=<n> drops the n-th transaction)"""
import sys, os, json, gzip, time, collections
sys.path.insert(0, 'scripts')
import taint
from slots import Resolver
out = sys.argv[1] if len(sys.argv) > 1 else 'out/taint'
logs = json.load(open('raw/pmlogs-A.json'))
txs = {}; pmlogs = collections.defaultdict(list)
for l in logs:
    h = l['transactionHash']
    txs[h] = (int(l['blockNumber'], 16), int(l['transactionIndex'], 16))
    pmlogs[h].append(l)
extra = []
if os.path.exists('out/known-touch.json') and not os.environ.get('NO_EXTRA'):
    # successful transactions that enter the PoolManager without a PoolManager log (scripts/known_touch.py)
    for d in json.load(open('out/known-touch.json'))['enterPoolManager']:
        if d['status'] == '0x1' and d['tx'] not in txs:
            txs[d['tx']] = (d['block'], d['index']); pmlogs[d['tx']] = []; extra.append(d['tx'])
order = sorted(txs, key=lambda h: txs[h])
drop = int(os.environ.get('DROP_TX', '-1'))
LIMIT = int(os.environ.get('LIMIT', '0'))
if LIMIT: order = order[:LIMIT]
G = taint.Global()
t0 = time.time(); tot = collections.Counter(); bad = []; perinfo = {}
rec = {}
if os.path.isdir('raw/blocks-O') and not os.environ.get('NO_RECEIPTS'):
    pass
for n, h in enumerate(order):
    if n == drop: continue
    p = f'raw/trace-M/{h}.txt.gz' if os.path.exists(f'raw/trace-M/{h}.txt.gz') else (f'raw/trace-extra/{h}.txt.gz' if h in extra else f'raw/trace/{h}.txt.gz')
    if not os.path.exists(p): bad.append((h, 'no trace')); continue
    tr = gzip.open(p, 'rt').read()
    if os.environ.get('FAULT') == 'flip-sload' and n == int(os.environ.get('FLIP_AT', '1000')):
        import re
        tr = re.sub(r' =([0-9a-f]+)', lambda m: ' =' + format(int(m.group(1), 16) ^ 1, 'x'), tr, count=1)
    if os.environ.get('FAULT') == 'flip-pm-sload' and n == int(os.environ.get('FLIP_AT', '1000')): taint.FLIP['next'] = True
    try:
        info = taint.run_tx(G, h, txs[h], tr)
    except Exception as e:
        bad.append((h, repr(e)[:200])); continue
    # check: PoolManager logs seen by the replay equal the eth_getLogs record of the transaction (order, topic0)
    mine = [t0_ for (a, t0_) in info['logaddrs'] if a == taint.PM]
    theirs = [l['topics'][0][2:] for l in pmlogs[h]]
    if mine != theirs: bad.append((h, f'pm logs differ: replay {len(mine)} record {len(theirs)}'))
    if info['warn']: bad.append((h, 'warn ' + ';'.join(info['warn'][:3])))
    tot['steps'] += info['steps']; tot['pmreads'] += info['pmreads']; tot['pmwrites'] += info['pmwrites']; tot['logs'] += info['logs']; tot['tx'] += 1
    perinfo[h] = {'steps': info['steps'], 'logs': info['logaddrs'], 'block': txs[h][0], 'index': txs[h][1]}
    if n % 500 == 0: print(n, len(order), round(time.time() - t0), dict(tot), len(bad), flush=True)
R = Resolver(G.keccak.keys())
# transitive confirmation: ancestors of versions that reached a log
children_logged = set(i for i in range(1, len(G.ver)) if G.ver[i]['log'] is not None)
tlog = set(); stack = list(children_logged)
while stack:
    i = stack.pop()
    for p in G.ver[i]['parents']:
        if p not in tlog:
            tlog.add(p); stack.append(p)
live = set(G.cur.values())
vers = []
for i in range(1, len(G.ver)):
    v = G.ver[i]
    kind = R.resolve(v['slot'])
    if v['log'] is not None: cls = 'log'
    elif i in tlog: cls = 'log-via-descendant'
    elif v['native']: cls = 'native-value-only'
    elif v['branch']: cls = 'branch-only'
    elif v['reads']: cls = 'read-no-sink'
    else: cls = 'never-read'
    vers.append({'id': i, 'slot': hex(v['slot']), 'value': hex(v['value']), 'kind': list(kind), 'origin': v['origin'], 'tx': v['tx'], 'pc': v.get('pc'),
                 'block': txs[v['tx']][0], 'live': i in live, 'class': cls, 'log': v['log'], 'pmlog': v['pmlog'], 'ext': v['ext'], 'logn': v['logn'],
                 'branch': v['branch'], 'native': v['native'], 'reads': v['reads'], 'readtxs': len(v['readtx']), 'readtxList': sorted(v['readtx'], key=lambda h: txs[h])[:6], 'parents': sorted(v['parents']),
                 'descLog': i in tlog})
json.dump({'versions': vers, 'breaks': G.breaks, 'bad': bad, 'totals': dict(tot), 'order': order, 'poolkeys': {format(k, '064x'): b.hex() for k, b in R.poolkey.items()}, 'posPre': {format(k, '064x'): b.hex() for k, b in R.h.items() if len(b) == 58}},
          open(out + '-versions.json', 'w'))
json.dump(perinfo, open(out + '-txinfo.json', 'w'))
# summary tables
def table(sel):
    t = collections.defaultdict(collections.Counter)
    for v in vers:
        if sel(v): t[v['kind'][0]][v['class']] += 1
    return {k: dict(c) for k, c in sorted(t.items())}
summ = {'totals': dict(tot), 'bad': len(bad), 'badExamples': bad[:10], 'breaks': len(G.breaks), 'breakExamples': G.breaks[:10],
        'versionsEverWritten': table(lambda v: v['origin'] == 'written'),
        'liveNonzero': table(lambda v: v['live'] and v['origin'] in ('written', 'unknown-writer') and int(v['value'], 16) != 0),
        'liveZeroWritten': table(lambda v: v['live'] and v['origin'] == 'written' and int(v['value'], 16) == 0),
        'origins': dict(collections.Counter(v['origin'] for v in vers)), 'seconds': round(time.time() - t0)}
json.dump(summ, open(out + '-summary.json', 'w'), indent=1)
print(json.dumps(summ, indent=1))
