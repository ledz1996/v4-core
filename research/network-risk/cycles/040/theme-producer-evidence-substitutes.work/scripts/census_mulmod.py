"""Stream the per-block census files of the cycle 33 validator runs (and of this cycle's runs) and keep, for MULMOD only,
per (code address, pc): executions, wide executions by class, blocks, first and last block, one example per class and up to 4
distinct values seen in each operand position. Reads 'bn op cl addr pc n org a b c' lines on stdin (already filtered to op 9).
Also keeps every PoolManager record class per pc for all opcodes when PM lines are fed with --pm.
Usage: zcat census.txt.gz | awk '$2==9' | census_mulmod.py <out.json> <label>"""
import sys, json
out, label = sys.argv[1], sys.argv[2]
S = {}
blocks = set(); lines = 0
for ln in sys.stdin:
    f = ln.split()
    if len(f) != 10: continue
    bn, op, cl, ad, pc, n, org, a, b, c = f
    if op != '9': continue
    lines += 1
    bn = int(bn); cl = int(cl); n = int(n)
    blocks.add(bn)
    k = ad + ':' + pc
    e = S.get(k)
    if e is None:
        e = S[k] = {'cls': {}, 'first': bn, 'last': bn, 'A': [], 'B': [], 'N': [], 'wideBlocks': 0, '_lb': -1}
    e['first'] = min(e['first'], bn); e['last'] = max(e['last'], bn)
    c2 = e['cls'].get(str(cl))
    if c2 is None: c2 = e['cls'][str(cl)] = {'n': 0, 'ex': [bn, org, a, b, c]}
    c2['n'] += n
    if cl in (1, 2):
        if e['_lb'] != bn: e['wideBlocks'] += 1; e['_lb'] = bn
        for key, v in (('A', a), ('B', b), ('N', c)):
            if v not in e[key] and len(e[key]) < 4: e[key].append(v)
for e in S.values(): e.pop('_lb')
json.dump({'label': label, 'lines': lines, 'blocksWithMulmod': len(blocks), 'minBlock': min(blocks) if blocks else None, 'maxBlock': max(blocks) if blocks else None, 'sites': S}, open(out, 'w'))
print(label, 'lines', lines, 'blocks', len(blocks), 'sites', len(S))
