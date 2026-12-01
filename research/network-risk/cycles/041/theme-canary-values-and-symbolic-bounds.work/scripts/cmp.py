"""Compare route outputs key by key. Usage: cmp.py name=file[:section] ... ; prints per sequence the differing keys."""
import sys, json
routes = {}
for a in sys.argv[1:]:
    n, f = a.split('=', 1)
    routes[n] = json.load(open(f))
res = {}
for seq in ('current', 'tight', 'tight128'):
    vals = {}
    for n, d in routes.items():
        if seq in d: vals[n] = d[seq]
    keys = sorted(set().union(*[set(v) for v in vals.values()]))
    diffs = []
    for k in keys:
        if k in ('currency1', 'poolId', 'native.spentByRunner', 'token.netSpentByRunner') or k.endswith('.keccak'): continue
        got = {n: v.get(k) for n, v in vals.items() if k in v}
        if len(set(got.values())) > 1 or len(got) < len(vals) and any(k.startswith(p) for p in ('s3.log', 's5.log')):
            diffs.append({'key': k, 'values': got})
    res[seq] = {'routes': list(vals), 'keysCompared': len(keys), 'diffs': diffs}
    print(seq, list(vals), 'keys', len(keys), 'diffs', len(diffs))
    for d in diffs[:12]: print('  ', d)
if len(sys.argv) and '--out' not in sys.argv: pass
json.dump(res, open('out/cmp-last.json', 'w'), indent=1)
