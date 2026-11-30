"""Method 2, shares no code with taint.py: the replica node itself re-executes a mined transaction at its place in the block
(debug_traceCallMany with transactionIndex) with one PoolManager word replaced, and the receipt-visible outcome (status,
gas used, logs) is compared with the unperturbed run and with the mined receipt.
Usage: perturb.py <per-cell sample size> <seed>"""
import sys, json, random, collections, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, 'scripts')
from rpc import *
K = int(sys.argv[1]); SEED = int(sys.argv[2])
D = json.load(open('out/taint-versions.json'))
V = D['versions']; info = json.load(open('out/taint-txinfo.json'))
random.seed(SEED)
cells = collections.defaultdict(list)
for v in V:
    if v['origin'] != 'written' or int(v['value'], 16) == 0: continue
    if v['class'] == 'log': rt = [v['log'][0]]
    elif v['class'] in ('branch-only', 'read-no-sink', 'native-value-only', 'log-via-descendant'): rt = v['readtxList'][:2]
    else: continue
    rt = [h for h in rt if info[h]['block'] != v['block']]
    if rt: cells[(v['kind'][0], v['class'])].append((v, rt))
jobs = []
for key in sorted(cells):
    lst = cells[key]; random.shuffle(lst)
    for v, rt in lst[:K]: jobs.append((key, v, rt[0]))
print('jobs', len(jobs), flush=True)
def variants(val):
    bl = max(val.bit_length(), 1)
    out = {'xor1': val ^ 1, 'xor2^128': val ^ (1 << 128), 'xorTop': val ^ (1 << (bl - 1)), 'plus2^-10': (val + max(1, val >> 10)) % (1 << 256), 'zero': 0}
    return {k: x for k, x in out.items() if x != val}
def flat(fr, out):
    if fr.get('error'): return out
    for l in fr.get('logs', []): out.append((l['address'], tuple(l['topics']), l['data']))
    for ch in fr.get('calls', []): flat(ch, out)
    return out
txcache = {}
def run(ep, h, override):
    if h not in txcache:
        t = call(ep, 'eth_getTransactionByHash', [h]); r = call(ep, 'eth_getTransactionReceipt', [h]); txcache[h] = (t, r)
    t, r = txcache[h]
    c = {'from': t['from'], 'to': t['to'], 'gas': t['gas'], 'value': t['value'], 'data': t['input']}
    if t.get('maxFeePerGas'): c['maxFeePerGas'] = t['maxFeePerGas']; c['maxPriorityFeePerGas'] = t['maxPriorityFeePerGas']
    else: c['gasPrice'] = t['gasPrice']
    opts = {'tracer': 'callTracer', 'tracerConfig': {'withLog': True}}
    if override: opts['stateOverrides'] = {PM: {'stateDiff': override}}
    res = call(ep, 'debug_traceCallMany', [[{'transactions': [c]}], {'blockNumber': t['blockNumber'], 'transactionIndex': int(t['transactionIndex'], 16)}, opts], 180)
    fr = res[0][0]
    return (fr.get('error'), fr.get('gasUsed'), sorted(flat(fr, []))), (None if r['status'] == '0x1' else 'failed', r['gasUsed'], sorted((l['address'], tuple(l['topics']), l['data']) for l in r['logs']))
def job(a):
    n, (key, v, h) = a
    ep = 'AB'[n % 2]
    try:
        ctl, mined = run(ep, h, None)
        rec = {'kind': key[0], 'class': key[1], 'version': v['id'], 'slot': v['slot'], 'value': v['value'], 'tx': h, 'ep': ep,
               'controlEqualsMined': ctl == mined, 'controlLogsEqual': ctl[2] == mined[2], 'variants': {}}
        slot = '0x' + format(int(v['slot'], 16), '064x')
        same, _ = run(ep, h, {slot: '0x' + format(int(v['value'], 16), '064x')})
        rec['identityOverrideEqualsControl'] = same == ctl
        for name, x in variants(int(v['value'], 16)).items():
            p, _ = run(ep, h, {slot: '0x' + format(x, '064x')})
            rec['variants'][name] = 'logs' if (p[2] != ctl[2] or p[0] != ctl[0]) else ('gas' if p[1] != ctl[1] else 'none')
        return rec
    except Exception as e:
        return {'kind': key[0], 'class': key[1], 'version': v['id'], 'tx': h, 'error': str(e)[:200]}
out = []; t0 = time.time()
with ThreadPoolExecutor(4) as ex:
    for i, r in enumerate(ex.map(job, list(enumerate(jobs)))):
        out.append(r)
        if i % 25 == 0: print(i, len(jobs), round(time.time() - t0), flush=True)
json.dump(out, open(f'out/perturb-{SEED}.json', 'w'), indent=0)
tab = collections.defaultdict(collections.Counter)
for r in out:
    k = (r['kind'], r['class'])
    if 'error' in r: tab[k]['error'] += 1; continue
    tab[k]['n'] += 1; tab[k]['controlEqualsMined'] += r['controlEqualsMined']; tab[k]['identityOk'] += r['identityOverrideEqualsControl']
    vs = set(r['variants'].values())
    tab[k]['anyLogs'] += 'logs' in vs; tab[k]['gasOnly'] += ('logs' not in vs and 'gas' in vs); tab[k]['none'] += vs == {'none'}
    for name, o in r['variants'].items(): tab[k][f'{name}:{o}'] += 1
summ = {f'{k[0]}|{k[1]}': dict(c) for k, c in sorted(tab.items())}
json.dump(summ, open(f'out/perturb-{SEED}-summary.json', 'w'), indent=1)
for k, c in summ.items(): print(k, c)
