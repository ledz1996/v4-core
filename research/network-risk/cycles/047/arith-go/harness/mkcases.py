# Turn a candidate file into a case file (expected value from the mini-EVM on exact integers, srcspec cross-check, Go-model tags).
# usage: python3 mkcases.py <candidates.jsonl> <out.jsonl> <first_id>
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe, evm, srcspec as S
ex = evm.ExactOps(); mdls = {'tags_bor_v132': evm.GoOps('v132', 'bor'), 'tags_v124': evm.GoOps('v124', 'geth')}
nid = int(sys.argv[3]); out = []; bad = 0
for l in open(sys.argv[1]):
    c = json.loads(l)
    args = [a if isinstance(a, bool) else ([int(x) for x in a] if isinstance(a, list) else int(a)) for a in c['args']]
    k, d = probe.model(c['fn'], args, ex)
    s2 = S.spec(c['fn'], args)
    if s2 is not None and ((k, probe.decode(c['fn'], d)) if k == 'return' else (k, d)) != s2:
        bad += 1
    rec = {'id': nid, 'fn': c['fn'], 'args': c['args'], 'gen': c['gen'], 'note': c.get('note', ''), 'expect': [k, d], 'srcspec_checked': s2 is not None}
    for key, m in mdls.items():
        tr = []
        k2, d2 = probe.model(c['fn'], args, m, trace=tr)
        if (k2, d2) != (k, d):
            bad += 1
        rec[key] = sorted(set('%s@%d:%s' % (n, pc, t) for (pc, n, o, r, tags) in tr for t in tags))
    out.append(rec); nid += 1
with open(sys.argv[2], 'w') as f:
    for r in out: f.write(json.dumps(r) + '\n')
print(json.dumps({'cases': len(out), 'spec_or_model_mismatches': bad}))
