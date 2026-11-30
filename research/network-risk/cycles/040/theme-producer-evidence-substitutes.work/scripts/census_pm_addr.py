"""Second pass over census streams: (1) every distinct code address with any record, with its record count and first block;
(2) for the PoolManager address, per (op, class, pc): executions, blocks, first and last block and one example.
Usage: zcat census.txt.gz | census_pm_addr.py <out.json> <label> <pm address lowercase>"""
import sys, json
out, label, pm = sys.argv[1], sys.argv[2], sys.argv[3]
A = {}; P = {}; blocks = set(); pmblocks = set(); n = 0
for ln in sys.stdin:
    f = ln.split()
    if len(f) != 10: continue
    n += 1
    bn = int(f[0]); ad = f[3]
    blocks.add(bn)
    a = A.get(ad)
    if a is None: A[ad] = [1, bn]
    else: a[0] += 1
    if ad == pm:
        pmblocks.add(bn)
        k = f[1] + ':' + f[2] + ':' + f[4]
        e = P.get(k)
        if e is None: e = P[k] = {'n': 0, 'blocks': 0, 'first': bn, 'last': bn, 'ex': [bn, f[6], f[7], f[8], f[9]], '_lb': -1}
        e['n'] += int(f[5]); e['first'] = min(e['first'], bn); e['last'] = max(e['last'], bn)
        if e['_lb'] != bn: e['blocks'] += 1; e['_lb'] = bn
for e in P.values(): e.pop('_lb')
json.dump({'label': label, 'lines': n, 'blocks': len(blocks), 'pmBlocks': len(pmblocks), 'minBlock': min(blocks) if blocks else None, 'maxBlock': max(blocks) if blocks else None, 'addresses': A, 'pm': P}, open(out, 'w'))
print(label, 'lines', n, 'blocks', len(blocks), 'pm blocks', len(pmblocks), 'addresses', len(A), 'pm keys', len(P))
