"""Join the perturbation samples of seeds 40 and 41 (distinct version and transaction pairs) into one table."""
import json, collections
P = [r for f in ('out/perturb-40.json', 'out/perturb-41.json') for r in json.load(open(f))]
seen = set(); Q = []
for r in P:
    k = (r.get('version'), r.get('tx'))
    if k in seen: continue
    seen.add(k); Q.append(r)
err = [r for r in Q if 'error' in r]; Q = [r for r in Q if 'variants' in r]
def grp(c): return 'log' if c == 'log' else ('descendant' if c == 'log-via-descendant' else 'no-log-sink')
tab = collections.defaultdict(collections.Counter)
for r in Q:
    g = grp(r['class']); vs = r['variants']; s = set(vs.values())
    for key in ((r['kind'], g), ('ALL', g)):
        t = tab[key]; t['n'] += 1; t['anyLogs'] += 'logs' in s; t['gasOnly'] += ('logs' not in s and 'gas' in s); t['none'] += s == {'none'}
        t['xor1_logs'] += vs.get('xor1') == 'logs'; t['xor1_gas'] += vs.get('xor1') == 'gas'; t['xor1_none'] += vs.get('xor1') == 'none'
        t['plus_logs'] += vs.get('plus2^-10') == 'logs'; t['zero_logs'] += vs.get('zero') == 'logs'
out = {f'{k[0]}|{k[1]}': dict(v) for k, v in sorted(tab.items())}
json.dump({'jobs': len(Q), 'errors': len(err), 'controlEqualsMined': sum(r['controlEqualsMined'] for r in Q), 'identityOk': sum(r['identityOverrideEqualsControl'] for r in Q),
           'byEndpoint': dict(collections.Counter(r['ep'] for r in Q)), 'table': out}, open('out/perturb-combined.json', 'w'), indent=1)
print(len(Q), len(err))
