"""Dynamic literal census (lead L-1393) from the L lines of the census build: every wide MULMOD of every contract in the
blocks replayed, with the class of each operand taken from a shadow stack in the interpreter loop.
Classes: 0 not constant; 1 PUSH in the same dynamic basic block (through DUP and SWAP); 2 PUSH in an earlier block of the
same frame; 3 computed only from constants by an instruction of the same block (the tag does not check where the inputs came from, so this class is an upper bound); 4 computed only from constants, some from earlier blocks
(this includes values chosen by control flow, such as a price built from a tick by constant multiplications).
Cross-check: the static classification of cycle 40 (two analysers, per basic block) for the same sites. A site that is
a block literal there must be class 1 here, a folded one class 1 or 3, and a site with no block constant must not be 1 or 3.
LFAULT=1 reads class 2 as class 0 on purpose: the cross-block counts must drop to zero.
Usage: litcensus.py <out.json> <static rows json or -> <c41.txt> [...]"""
import sys, json, os, collections
out, staticp = sys.argv[1], sys.argv[2]
FAULT = os.environ.get('LFAULT') == '1'
PMA = '0xacb7e78fa05d562e0a5d3089ec896d57d057d38e'
NAMES = {2**96: '2^96', 2**128: '2^128', 10**6: '10^6', 2**256 - 1: '2^256-1'}
tot = collections.Counter(); per = {}; vals = collections.defaultdict(set); blocks = set()
tgt = collections.defaultdict(lambda: {'n': 0, 'sites': collections.Counter(), 'firstBlock': None})
for fn in sys.argv[3:]:
    for ln in open(fn):
        if ln[0] != 'L': continue
        f = ln.split(); bn = int(f[1]); ad = f[2].lower(); pc = int(f[3]); c = [f[4], f[5], f[6]]; n = int(f[7]); v = [int(f[8], 16), int(f[9], 16), int(f[10], 16)]
        if FAULT: c = ['0' if x == '2' else x for x in c]
        blocks.add(bn); tot[''.join(c)] += n
        s = per.setdefault((ad, pc), {'n': 0, 'cls': collections.Counter(), 'first': bn})
        s['n'] += n; s['cls'][''.join(c)] += n
        for i, pos in enumerate('abN'):
            if c[i] != '0':
                vals[(ad, pc, pos, c[i])].add(v[i])
                nm = NAMES.get(v[i])
                if nm and nm != '2^256-1':
                    t = tgt['%s %s class %s' % ('modulus' if pos == 'N' else 'multiplicand', nm, c[i])]
                    t['n'] += n; t['sites']['%s:%d' % (ad, pc)] += n
                    if t['firstBlock'] is None: t['firstBlock'] = bn
res = {'blocks': len(blocks), 'wideMulmod': sum(tot.values()), 'sites': len(per), 'byClassOfABN': dict(sorted(tot.items())), 'fault': FAULT,
       'withAConstantModulus': sum(n for k, n in tot.items() if k[2] != '0'), 'modulusPushEarlierBlock': sum(n for k, n in tot.items() if k[2] == '2'),
       'multiplicandPushEarlierBlock': sum(n for k, n in tot.items() if '2' in k[:2]),
       'targets': {k: {'n': v['n'], 'firstBlock': v['firstBlock'], 'sites': dict(v['sites'].most_common(12)), 'nSites': len(v['sites'])} for k, v in sorted(tgt.items())},
       'poolManagerSites': {str(pc): {'n': s['n'], 'classes': dict(s['cls'])} for (ad, pc), s in sorted(per.items()) if ad == PMA},
       'literalSlotsWithSeveralValues': {'class1': sum(1 for k, v in vals.items() if k[3] == '1' and len(v) > 1), 'class2': sum(1 for k, v in vals.items() if k[3] == '2' and len(v) > 1),
                                         'class3': sum(1 for k, v in vals.items() if k[3] == '3' and len(v) > 1), 'class4': sum(1 for k, v in vals.items() if k[3] == '4' and len(v) > 1)}}
if staticp != '-':
    rows = json.load(open(staticp))['rows']; S = {}
    for r in rows:
        if 'strict' in r: S[r['site']] = r
    agree = collections.Counter(); bad = []
    for (ad, pc), s in per.items():
        r = S.get('%s:%d' % (ad, pc))
        if r is None: agree['site not in the static table'] += s['n']; continue
        for cl, n in s['cls'].items():
            for i, pos in enumerate('abN'):
                st = 'strict' if (pos in r['strict'] and r['strict'][pos][1] is not None) else ('folded' if (pos in r['extended'] or pos in r['strict']) else 'none'); dy = cl[i]
                ok = (st == 'strict' and dy == '1') or (st == 'folded' and dy in '13') or (st == 'none' and dy in '024')
                # the static analysers carry a constant over a conditional jump that falls through (no JUMPDEST); the shadow stack starts a new block there
                carried = (st != 'none' and dy == '2')
                agree['operands agree' if ok else ('constant carried over a fall-through jump' if carried else 'operands disagree')] += n
                ok = ok or carried
                if not ok and len(bad) < 30: bad.append({'site': '%s:%d' % (ad, pc), 'operand': pos, 'static': st, 'dynamic': dy, 'n': n})
    res['staticCrossCheck'] = {'counts': dict(agree), 'disagreements': bad}
json.dump(res, open(out, 'w'), indent=1)
print(json.dumps({k: res[k] for k in res if k not in ('poolManagerSites',)})[:3000]); print(json.dumps(res['poolManagerSites']))
