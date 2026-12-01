# Per kernel / per branch table: operand (case) counts and how many of those cases each network answered in agreement.
# usage: python3 report.py <cases.jsonl> <out.json> <out.md> target[,target...]
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe, evm, u256go as G
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
cases = [json.loads(l) for l in open(sys.argv[1])]
targets = sys.argv[4].split(',')
M256 = (1 << 256) - 1
def parse(c):
    return [a if isinstance(a, bool) else ([int(x) for x in a] if isinstance(a, list) else int(a)) for a in c['args']]
models = {'v1.3.2 (nitro, bor, bsc, celo op-geth)': evm.GoOps('v132', 'bor'), 'v1.2.4 (libevm/avalanche)': evm.GoOps('v124', 'geth')}
tab = {}
site_pcs = {}
for c in cases:
    for mname, mdl in models.items():
        tr = []
        probe.model(c['fn'], parse(c), mdl, trace=tr)
        for (pc, name, ops_, r_, tags) in tr:
            if name == 'MULMOD':
                kern = 'MULMOD modulus 2^256-1 (FullMath L24)' if ops_[2] == M256 else 'MULMOD modulus = denominator (FullMath L48/L112, SqrtPriceMath L252)'
            else:
                kern = name
            site_pcs.setdefault(kern, set()).add(pc)
            for t in tags:
                tab.setdefault((kern, t), {}).setdefault(mname, set()).add(c['id'])
answered = {}
for t in targets:
    p = os.path.join(ROOT, 'results', '%s.answered.json' % t)
    if os.path.exists(p):
        a = json.load(open(p))
        answered[t] = {'ALL': set(a['answered_ids'])}
        for k, v in a['answered_ids_per_client'].items():
            answered[t][k] = set(v)
rows = []
for (kern, tag), per in sorted(tab.items()):
    ids = set().union(*per.values())
    row = {'kernel': kern, 'branch': tag, 'operand_sets': len(ids), 'by_library_version': {k: len(v) for k, v in per.items()},
           'networks': {t: len(ids & answered[t]['ALL']) for t in answered}}
    if 'polygon' in answered:
        row['polygon_per_build'] = {k.split('/')[1] if '/' in k else k: len(ids & v) for k, v in answered['polygon'].items() if k != 'ALL'}
    rows.append(row)
json.dump({'cases': len(cases), 'targets': targets, 'probe_pcs_per_kernel': {k: len(v) for k, v in site_pcs.items()}, 'rows': rows},
          open(sys.argv[2], 'w'), indent=1)
with open(sys.argv[3], 'w') as f:
    f.write('| kernel (opcode site) | branch | operand sets | ' + ' | '.join(targets) + ' |\n|---|---|---|' + '---|' * len(targets) + '\n')
    for r in rows:
        f.write('| %s | %s | %d | %s |\n' % (r['kernel'], r['branch'], r['operand_sets'], ' | '.join(str(r['networks'].get(t, 'n/a')) for t in targets)))
print('rows', len(rows))
