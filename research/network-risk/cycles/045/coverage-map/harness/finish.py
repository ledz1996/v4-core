import json, sys, os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
raw = json.load(open('mutants_raw.json'))
raw2 = json.load(open('mutants_raw_default.json')) if os.path.exists('mutants_raw_default.json') else {}
out = []
for mid in sorted(raw):
    e = raw[mid]
    runs = dict(e.get('runs', {}))
    for k, v in raw2.get(mid, {}).get('runs', {}).items():
        runs[k] = v
    e2 = dict(id=mid, category=e['category'], file=e['file'], line=e['line'], original=e['original'], mutated=e['mutated'], note=e.get('note', ''))
    e2['results'] = {}
    for k, v in runs.items():
        e2['results'][k] = dict(status=v['status'], killing_tests=v['killers'], n_failing_tests=v['n_failed'], secs=v['secs'], command=v['cmd'])
    out.append(e2)
json.dump(dict(note='profile debug = FOUNDRY_PROFILE=debug (solc 0.8.26, no viaIR, optimizer 200), full test suite minus the known failing TickMath fuzz test, 1000 fuzz runs seed 0x4444; profile default = repository default (viaIR, runs 44444444). noiso = plain forge test, iso = forge test --isolate.', mutants=out), open('mutants.json', 'w'), indent=1)
from collections import Counter
c = Counter()
for e in out:
    for k, v in e['results'].items(): c[(k, v['status'])] += 1
print(len(out), dict(c))
