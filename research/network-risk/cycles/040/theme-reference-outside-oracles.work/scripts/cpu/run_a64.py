"""a64_compare.py over all routines, 100,000 cases each (keccak_f 2,000), merged into out/a64-model.json. usage: run_a64.py [workers]"""
import json, os, sys, subprocess, concurrent.futures as cf
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..', '..'); OUT = os.path.join(W, 'out', 'a64'); os.makedirs(OUT, exist_ok=True)
workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
R = ['mul256', 'add256', 'sub256', 'lt256', 'slt256', 'iszero256', 'select256', 'shl256', 'shr256', 'sar256', 'divrem512', 'mulmod256', 'addmod256', 'jumpdest_scalar']
plan = [(r, 25000, 9000 + s) for r in R for s in range(4)] + [('keccak_f', 500, 9100 + s) for s in range(4)]
def one(job):
    r, n, seed = job; o = os.path.join(OUT, f'{r}.{seed}.json')
    if not os.path.exists(o): subprocess.run([sys.executable, os.path.join(HERE, 'a64_compare.py'), r, str(n), str(seed), o], capture_output=True, text=True)
    return json.load(open(o))
with cf.ThreadPoolExecutor(workers) as ex: res = list(ex.map(one, plan))
agg = {}; mn = set()
for j in res:
    a = agg.setdefault(j['routine'], {'cases': 0, 'equal': 0, 'different': 0, 'modelGapCases': 0, 'gaps': {}, 'instructions': 0})
    a['cases'] += j['cases']; a['equal'] += j['equal']; a['different'] += j['different']; a['modelGapCases'] += sum(j['modelGaps'].values()); a['instructions'] += j['instructionsExecutedInModel']
    for k, v in j['modelGaps'].items(): a['gaps'][k] = a['gaps'].get(k, 0) + v
    mn |= set(j['mnemonics'])
summ = {'totalCases': sum(a['cases'] for a in agg.values()), 'equal': sum(a['equal'] for a in agg.values()), 'different': sum(a['different'] for a in agg.values()),
        'modelGapCases': sum(a['modelGapCases'] for a in agg.values()), 'instructionsExecutedInModel': sum(a['instructions'] for a in agg.values()), 'mnemonicsExecuted': sorted(mn)}
json.dump({'summary': summ, 'perRoutine': agg, 'runs': [{k: v for k, v in j.items() if k != 'mnemonics'} for j in res]}, open(os.path.join(W, 'out', 'a64-model.json'), 'w'), indent=1)
print(json.dumps({k: v for k, v in summ.items() if k != 'mnemonicsExecuted'}))
for r, a in agg.items(): print(r, a['cases'], 'equal', a['equal'], 'different', a['different'], 'gaps', a['gaps'])
