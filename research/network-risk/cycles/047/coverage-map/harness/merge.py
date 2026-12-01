# merge debug sweep + default recheck into mutants.json
import json, os
R = '/home/user/v4-core/research/network-risk/cycles/047/coverage-map/'
dbg = json.load(open(R + 'results/mutants_debug.json'))
dft = json.load(open(R + 'results/mutants_default.json')) if os.path.exists(R + 'results/mutants_default.json') else {}
extra = json.load(open(R + 'results/annotations.json')) if os.path.exists(R + 'results/annotations.json') else {}
out = []
for k in sorted(dbg):
    e = dict(dbg[k]); e['runs'] = dict(e['runs'])
    for rk, rv in dft.get(k, {}).get('runs', {}).items(): e['runs'][rk] = rv
    st = {rk: rv['status'] for rk, rv in e['runs'].items()}
    dsurv = [m for m in ('noiso', 'iso') if st.get('debug_' + m) == 'survived']
    if not dsurv: verdict = 'killed'
    elif all(st.get('default_' + m) == 'survived' for m in dsurv): verdict = 'survivor(' + ','.join(dsurv) + ')'
    elif any(('default_' + m) not in st for m in dsurv): verdict = 'debug-survivor-not-rechecked'
    else: verdict = 'killed-under-default'
    if any(v == 'invalid' for v in st.values()): verdict = 'invalid'
    e['verdict'] = verdict; e.update(extra.get(k, {}))
    out.append(e)
json.dump({'profile_note': 'debug = FOUNDRY_PROFILE=debug (via_ir=false, optimizer_runs=200); default = foundry.toml default (via_ir, optimizer_runs 44444444, cancun). FOUNDRY_FUZZ_RUNS=1000, FOUNDRY_FUZZ_SEED=0x4444, --fail-fast, relation fuzz test excluded.',
           'mutants': out}, open(R + 'mutants.json', 'w'), indent=1)
from collections import Counter
print(Counter(e['verdict'] for e in out))
