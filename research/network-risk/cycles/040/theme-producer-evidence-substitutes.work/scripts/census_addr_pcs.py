"""Third pass: per (address, op, class, pc) records for a given set of code addresses.
Usage: zcat census.txt.gz | census_addr_pcs.py <out.json> <label> <address list file>"""
import sys, json
out, label = sys.argv[1], sys.argv[2]
S = {l.strip() for l in open(sys.argv[3]) if l.strip()}
P = {}
for ln in sys.stdin:
    f = ln.split()
    if len(f) != 10 or f[3] not in S: continue
    bn = int(f[0]); k = f[3] + ':' + f[1] + ':' + f[2] + ':' + f[4]
    e = P.get(k)
    if e is None: e = P[k] = {'n': 0, 'blocks': 0, 'first': bn, 'last': bn, 'ex': [bn, f[6], f[7], f[8], f[9]], '_lb': -1}
    e['n'] += int(f[5]); e['first'] = min(e['first'], bn); e['last'] = max(e['last'], bn)
    if e['_lb'] != bn: e['blocks'] += 1; e['_lb'] = bn
for e in P.values(): e.pop('_lb')
json.dump({'label': label, 'records': P}, open(out, 'w')); print(label, len(P))
