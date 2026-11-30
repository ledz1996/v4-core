"""HyperEVM: combine the dynamic shadow-stack census with the two static analysers.
For every wide MULMOD record (addr, pc, class string) the dynamic strict and extended literal positions are compared with
static method 1 (litsites.analyse) and method 2 (litsites2.js). Counts per literal value and position are reported from the
dynamic classes (value taken from the recorded operands), with the number confirmed by both static methods.
Usage: hl_classify.py <out.json> <js.jsonl> <state1.json> [state2.json ...]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import litsites
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
outp, jsp, states = sys.argv[1], sys.argv[2], sys.argv[3:]
JS = {}
for ln in open(jsp):
    o = json.loads(ln); JS[o['file'][:-4]] = o['r']
NAMES = {2**96: '2^96', 2**128: '2^128', 10**6: '10^6', 2**256 - 1: '2^256-1'}
nm = lambda v: NAMES.get(v, hex(v))
M = {}; tot = {'blocks': 0, 'txs': 0, 'steps': 0, 'resync': 0, 'mism': 0, 'chk': 0, 'failed': 0}
for sp in states:
    s = json.load(open(sp))
    tot['blocks'] += len(s['done']); tot['txs'] += s['txs']; tot['steps'] += s['n']; tot['resync'] += s['resync']; tot['mism'] += s['mism']; tot['chk'] += s['chk']; tot['failed'] += len(s['failed'])
    for k, e in s['m'].items():
        o = M.setdefault(k, {'n': 0, 'blocks': 0, 'first': e['first'], 'last': e['last'], 'ex': e['ex']})
        o['n'] += e['n']; o['blocks'] += e['blocks']; o['first'] = min(o['first'], e['first']); o['last'] = max(o['last'], e['last'])
cache = {}
def static(ad):
    if ad not in cache:
        p = os.path.join(W, 'raw', 'code-999', ad + '.hex')
        if not os.path.exists(p): cache[ad] = None
        else:
            code = litsites.load(p); cache[ad] = (code, litsites.analyse(code, False), litsites.analyse(code, True))
    return cache[ad]
cmp = {'wideRecords': 0, 'wideExec': 0, 'allRecords': 0, 'allExec': 0, 'unresolved': 0, 'unresolvedExec': 0, 'agreeAll3': 0, 'dynVsStaticDiff': 0, 'staticMethodsDiff': 0, 'valueDiff': 0}
lit = {}; diffs = []; stackOnlyWide = 0
for k, e in M.items():
    ad, pc, wide, cls = k.split(':'); pc = int(pc); wide = wide == '1'
    cmp['allRecords'] += 1; cmp['allExec'] += e['n']
    if wide: cmp['wideRecords'] += 1; cmp['wideExec'] += e['n']
    s = static(ad)
    if s is None or pc >= len(s[0]) or s[0][pc] != 0x09 or pc not in s[1]:
        cmp['unresolved'] += 1; cmp['unresolvedExec'] += e['n']
        if wide and len(diffs) < 30: diffs.append(['unresolved', k, e['n']])
        continue
    j = JS.get(ad)
    vals = [int(x, 16) for x in e['ex'][1:4]]
    okall = True
    for notion, r, lim in (('strict', s[1][pc], 3), ('extended', s[2][pc], 2)):
        for i, p in enumerate('abN'):
            d = int(cls[i]); dl = (d & 3) >= lim
            x = r[p]; y = j[notion][str(pc)][p] if j else 'missing'
            if (x is None) != (y is None) or (x is not None and (int(y['v']) != x['v'] or y['push'] != x['push'])):
                cmp['staticMethodsDiff'] += 1; okall = False
            if dl != (x is not None):
                cmp['dynVsStaticDiff'] += 1; okall = False
                if len(diffs) < 30: diffs.append(['dyn/static', notion, p, k, d, None if x is None else nm(x['v']), e['n']])
            elif x is not None and x['v'] != vals[i]:
                cmp['valueDiff'] += 1; okall = False
            if notion == 'strict' and dl and wide:
                direct = (d & 4) == 0
                kk = '%s|%s|%s' % ('modulus' if p == 'N' else 'multiplicand', nm(vals[i]), 'direct PUSH' if direct else 'folded')
                L = lit.setdefault(kk, {'exec': 0, 'records': 0, 'blocks': 0, 'contracts': set(), 'example': None, 'confirmedByBothStatic': 0})
                L['exec'] += e['n']; L['records'] += 1; L['blocks'] += e['blocks']; L['contracts'].add(ad)
                if x is not None and x['v'] == vals[i]: L['confirmedByBothStatic'] += e['n']
                if L['example'] is None: L['example'] = {'site': ad + ':' + str(pc), 'ex': e['ex']}
    if okall: cmp['agreeAll3'] += 1
    if wide and all((int(c) & 3) < 3 for c in cls): stackOnlyWide += e['n']
for L in lit.values(): L['contracts'] = sorted(L['contracts'])
json.dump({'totals': tot, 'compare': cmp, 'wideWithNoStrictLiteral': stackOnlyWide, 'byLiteral': lit, 'diffs': diffs}, open(outp, 'w'), indent=0)
print(json.dumps(tot)); print(json.dumps(cmp)); print('wide with no strict block literal', stackOnlyWide)
for kk in sorted(lit, key=lambda x: -lit[x]['exec']):
    L = lit[kk]; print('%-60s exec %8d confirmed %8d records %4d contracts %3d' % (kk[:60], L['exec'], L['confirmedByBothStatic'], L['records'], len(L['contracts'])))
for d in diffs[:12]: print(d)
