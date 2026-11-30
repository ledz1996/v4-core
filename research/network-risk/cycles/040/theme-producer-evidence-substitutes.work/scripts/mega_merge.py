"""Merge the MULMOD site files of the MegaETH validator runs into one {addr:pc -> wide n, wideBlocks, first, last, ex, A, B, N}."""
import json, sys
out = {}; meta = []
for f in sys.argv[2:]:
    j = json.load(open(f)); meta.append({k: j[k] for k in ('label', 'lines', 'blocksWithMulmod', 'minBlock', 'maxBlock')})
    for k, e in j['sites'].items():
        w = sum(e['cls'].get(c, {'n': 0})['n'] for c in ('1', '2'))
        o = out.setdefault(k, {'wide': 0, 'exec': 0, 'wideBlocks': 0, 'first': e['first'], 'last': e['last'], 'ex': None, 'A': [], 'B': [], 'N': []})
        o['wide'] += w; o['exec'] += e['cls'].get('0', {'n': 0})['n']; o['wideBlocks'] += e['wideBlocks']
        o['first'] = min(o['first'], e['first']); o['last'] = max(o['last'], e['last'])
        for c in ('1', '2'):
            if c in e['cls'] and o['ex'] is None: o['ex'] = e['cls'][c]['ex']
        for p in 'ABN':
            for v in e[p]:
                if v not in o[p] and len(o[p]) < 8: o[p].append(v)
json.dump(out, open(sys.argv[1], 'w')); print(json.dumps(meta)); print('sites', len(out), 'wide sites', sum(1 for e in out.values() if e['wide']), 'wide exec', sum(e['wide'] for e in out.values()), 'exec', sum(e['exec'] for e in out.values()))
