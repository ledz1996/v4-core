#!/usr/bin/env python3
# Planted faults for the R1 comparison: the reference is made wrong in one place and compared with the words a Monad
# provider returned (out/r1-<provider>.json). A fault counts as caught when at least one scenario is flagged.
import sys, json
import r1
ep = sys.argv[1]
rows = json.load(open(f'../out/r1-{ep}.json'))['rows']
S = r1.build()
res = {}
for fault in (None, 'faultRound', 'faultWide', 'faultWideShift', 'faultDonate'):
    scs = []
    for s in S:
        for r in s['ref']:
            r = dict(r)
            if fault: r[fault] = True
            scs.append(r)
    refs = r1.goref(scs); k = 0; flagged = []
    for s, row in zip(S, rows):
        ro = refs[k:k + len(s['ref'])]; k += len(s['ref'])
        exp, note = r1.expected(s, ro)
        got = [(ok, d) for ok, d in row['got']]
        if r1.compare(exp, got): flagged.append(s['name'])
    res[fault or 'none'] = {'flaggedScenarios': len(flagged), 'caught': bool(flagged), 'examples': flagged[:3]}
    print(fault, len(flagged), flagged[:2])
json.dump(res, open(f'../out/r1-faults-{ep}.json', 'w'), indent=1)
