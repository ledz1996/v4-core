"""Measure the model-versus-processor harness: plant one fault at a time in the model (cpu_compare.py FAULTS) and see
whether a comparison of up to 5,000 cases on the named routines notices. Writes out/cpu-faults.json."""
import json, os, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..', '..'); OUT = os.path.join(W, 'out', 'cpufaults'); os.makedirs(OUT, exist_ok=True)
PLAN = [('adc-drops-carry-in', [('gcc-O2', 'add256'), ('gcc-O2', 'mul256')]),
        ('mul-high-half-off-by-one', [('gcc-O2', 'mul256')]),
        ('div-remainder-off-when-quotient-max', [('gcc-O2', 'divrem512'), ('gcc-O2', 'mulmod256')]),
        ('shr-count-64-treated-as-0-on-shrd', [('clang-O2', 'shr256'), ('clang-O2', 'sar256'), ('clang-O2', 'divrem512')]),
        ('sbb-borrow-flag-inverted-on-equal', [('gcc-O2', 'sub256'), ('gcc-O2', 'divrem512'), ('gcc-O2', 'lt256')]),
        ('cmov-condition-b-as-be', [('gcc-O2', 'lt256'), ('gcc-O2', 'add256')]),
        ('pcmpeqb-misses-lane-15', [('scan-gcc-avx2', 'jumpdest_vector'), ('scan-clang-sse2', 'jumpdest_vector')])]
out = []
for fault, targets in PLAN:
    rec = {'fault': fault, 'runs': [], 'caught': False}
    for lib, r in targets:
        o = os.path.join(OUT, f'{fault}.{lib}.{r}.json')
        subprocess.run([sys.executable, os.path.join(HERE, 'cpu_compare.py'), lib, r, '5000', '4242', o, '--fault', fault], capture_output=True, text=True)
        j = json.load(open(o)); rec['runs'].append({'lib': lib, 'routine': r, 'equalBeforeFirstDifference': j['equal'], 'different': j['different'], 'modelGaps': j['modelGaps']})
        if j['different']: rec['caught'] = True; break
    out.append(rec); print(fault, 'caught' if rec['caught'] else 'NOT CAUGHT', rec['runs'][-1], flush=True)
summ = {'faults': len(out), 'caught': sum(r['caught'] for r in out), 'notCaught': [r['fault'] for r in out if not r['caught']], 'seed': 4242}
json.dump({'summary': summ, 'faults': out}, open(os.path.join(W, 'out', 'cpu-faults.json'), 'w'), indent=1); print(json.dumps(summ))
