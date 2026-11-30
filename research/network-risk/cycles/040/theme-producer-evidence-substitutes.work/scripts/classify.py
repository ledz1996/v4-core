"""Classify the wide MULMOD records of a network by block literal operand.
Inputs: merged site records {addr:pc -> {wide n, blocks, examples, distinct operand values}} and the code files.
Static method 1 (litsites.analyse) and method 2 (litsites2.js --dir output) are both applied; a site counts only when both
agree. The recorded operand values are then compared with the static literal (a mismatch is a harness error).
Usage: classify.py <chainId> <sites.json> <js.jsonl> <out.json>"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import litsites
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cid, sitesp, jsp, outp = sys.argv[1:5]
sites = json.load(open(sitesp))
JS = {}
for ln in open(jsp):
    o = json.loads(ln); JS[o['file'][:-4]] = o['r']
NAMES = {2**96: '2^96', 2**128: '2^128', 10**6: '10^6', 2**256 - 1: '2^256-1'}
def nm(v): return NAMES.get(v, hex(v))
cache = {}
def static(ad):
    if ad not in cache:
        p = os.path.join(W, 'raw', 'code-' + cid, ad + '.hex')
        if not os.path.exists(p): cache[ad] = None
        else:
            code = litsites.load(p)
            cache[ad] = (code, litsites.analyse(code, False), litsites.analyse(code, True))
    return cache[ad]
tot = {'wideExec': 0, 'wideSites': 0, 'unresolved': 0, 'unresolvedExec': 0, 'methodsDisagree': 0, 'valueMismatch': 0, 'stackOnlyExec': 0, 'stackOnlySites': 0}
lit = {}     # (position, literal name, notion) -> {exec, sites, blocksSum, contracts, example}
rows = []
for k, e in sites.items():
    ad, pc = k.split(':'); pc = int(pc)
    w = e['wide']
    if not w: continue
    tot['wideExec'] += w; tot['wideSites'] += 1
    s = static(ad)
    if s is None or pc >= len(s[0]) or s[0][pc] != 0x09 or pc not in s[1]:
        tot['unresolved'] += 1; tot['unresolvedExec'] += w
        rows.append({'site': k, 'wide': w, 'status': 'unresolved', 'codeLen': None if s is None else len(s[0])}); continue
    j = JS.get(ad)
    def n1(x): return None if x is None else [x['v'], x['push']]
    def n2(x): return None if x is None else [int(x['v']), x['push']]
    r1s, r1e = s[1][pc], s[2][pc]
    ok = j is not None and all(n1(r1s[p]) == n2(j['strict'][str(pc)][p]) and n1(r1e[p]) == n2(j['extended'][str(pc)][p]) for p in 'abN')
    if not ok:
        tot['methodsDisagree'] += 1; rows.append({'site': k, 'wide': w, 'status': 'methods disagree'}); continue
    row = {'site': k, 'wide': w, 'wideBlocks': e['wideBlocks'], 'first': e['first'], 'last': e['last'], 'ex': e['ex'], 'strict': {}, 'extended': {}}
    anyc = False
    for notion, r in (('strict', r1s), ('extended', r1e)):
        for p in 'abN':
            x = r[p]
            if x is None: continue
            anyc = True
            row[notion][p] = [nm(x['v']), x['push']]
            seen = e[{'a': 'A', 'b': 'B', 'N': 'N'}[p]]
            if any(int(v, 16) != x['v'] for v in seen):
                tot['valueMismatch'] += 1; row['valueMismatch'] = True
            kk = '%s|%s|%s' % ('modulus' if p == 'N' else 'multiplicand', nm(x['v']), notion)
            L = lit.setdefault(kk, {'exec': 0, 'sites': 0, 'blocks': 0, 'contracts': set(), 'example': None, 'push': 0})
            L['exec'] += w; L['sites'] += 1; L['blocks'] += e['wideBlocks']; L['contracts'].add(ad)
            if x['push'] is not None: L['push'] += w
            if L['example'] is None: L['example'] = {'site': k, 'ex': e['ex'], 'pushPc': x['push']}
    if not anyc: tot['stackOnlyExec'] += w; tot['stackOnlySites'] += 1
    rows.append(row)
for L in lit.values(): L['contracts'] = sorted(L['contracts'])
json.dump({'chainId': cid, 'totals': tot, 'byLiteral': lit, 'rows': rows}, open(outp, 'w'), indent=0)
print(json.dumps(tot))
for kk in sorted(lit, key=lambda x: -lit[x]['exec']):
    L = lit[kk]; print('%-50s exec %9d sites %4d contracts %4d blocks(sum) %7d' % (kk, L['exec'], L['sites'], len(L['contracts']), L['blocks']))
