"""Run cpu_compare.py over the plan below, a few processes at a time, and merge into out/cpu-model.json.
Eleven routines get 100,000 cases on the main build (four shards with different seeds). mulmod256, addmod256 and the
two jump destination scans get 12,000 to 20,000 and keccak_f 96, because the model runs about 60,000 instructions a
second per core here and two of this machine's four cores were taken by other work; the counts are stated in the output.
usage: run_cpu.py [workers]"""
import json, os, sys, subprocess, concurrent.futures as cf, collections
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..', '..'); OUT = os.path.join(W, 'out', 'cpu'); os.makedirs(OUT, exist_ok=True)
workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
INT = ['mul256', 'add256', 'sub256', 'lt256', 'slt256', 'iszero256', 'select256', 'shl256', 'shr256', 'sar256', 'divrem512', 'mulmod256', 'addmod256', 'jumpdest_scalar']
plan = []  # (lib, routine, cases, seed)
LIGHT = ['mul256', 'add256', 'sub256', 'lt256', 'slt256', 'iszero256', 'select256', 'shl256', 'shr256', 'sar256', 'divrem512']   # 100,000 cases each on the main build
HEAVY = {'mulmod256': 3000, 'addmod256': 3000, 'jumpdest_scalar': 5000}                                                          # per shard, four shards: 12,000 to 20,000 cases
for r in INT:
    per = 25000 if r in LIGHT else HEAVY[r]
    for sh in range(4): plan.append(('gcc-O2', r, per, 5000 + sh))
    for lib, seed in (('gcc-O2-bmi', 6000), ('gcc-O1', 6100), ('clang-O2', 6200), ('clang-O2-bmi', 6300)): plan.append((lib, r, 1000, seed))
    plan.append(('gcc-O0', r, 300, 6400))
for sh in range(4): plan.append(('scan-gcc-avx2', 'jumpdest_vector', 5000, 7000 + sh))
for lib in ('scan-gcc-sse2', 'scan-clang-sse2', 'scan-clang-avx2'): plan.append((lib, 'jumpdest_vector', 3000, 7100))
for sh in range(8): plan.append(('gcc-O0-norot', 'keccak_f', 12, 8000 + sh))                                                     # 96 permutations, about 127,000 modelled instructions each
for lib in ('gcc-O2', 'gcc-O2-bmi', 'clang-O2', 'clang-O2-bmi'): plan.append((lib, 'keccak_f', 5, 8100))                       # expected to be model gaps (rol, rorx)
def one(job):
    lib, r, n, seed = job; o = os.path.join(OUT, f'{lib}.{r}.{seed}.json')
    if not os.path.exists(o): subprocess.run([sys.executable, os.path.join(HERE, 'cpu_compare.py'), lib, r, str(n), str(seed), o], capture_output=True, text=True)
    return json.load(open(o)) if os.path.exists(o) else {'lib': lib, 'routine': r, 'cases': n, 'seed': seed, 'error': 'no output'}
plan.sort(key=lambda j: -j[2])
with cf.ThreadPoolExecutor(workers) as ex: res = list(ex.map(one, plan))
agg = {}; mn = collections.Counter(); bylib = {}
for j in res:
    if 'error' in j: continue
    a = agg.setdefault(j['routine'], {'cases': 0, 'equal': 0, 'different': 0, 'modelGapCases': 0, 'gaps': collections.Counter(), 'instructions': 0, 'builds': {}})
    a['cases'] += j['cases']; a['equal'] += j['equal']; a['different'] += j['different']; g = sum(j['modelGaps'].values()); a['modelGapCases'] += g; a['gaps'].update(j['modelGaps']); a['instructions'] += j['instructionsExecutedInModel']
    b = a['builds'].setdefault(j['lib'], {'cases': 0, 'equal': 0, 'different': 0, 'gaps': 0}); b['cases'] += j['cases']; b['equal'] += j['equal']; b['different'] += j['different']; b['gaps'] += g
    mn.update(j['mnemonics'])
for a in agg.values(): a['gaps'] = dict(a['gaps'])
summ = {'runs': len(res), 'totalCases': sum(a['cases'] for a in agg.values()), 'equal': sum(a['equal'] for a in agg.values()), 'different': sum(a['different'] for a in agg.values()),
        'modelGapCases': sum(a['modelGapCases'] for a in agg.values()), 'instructionsExecutedInModel': sum(mn.values()), 'mnemonicsExecuted': dict(mn.most_common())}
json.dump({'summary': summ, 'perRoutine': agg, 'runs': [{k: v for k, v in j.items() if k != 'mnemonics'} for j in res]}, open(os.path.join(W, 'out', 'cpu-model.json'), 'w'), indent=1)
print(json.dumps({k: v for k, v in summ.items() if k != 'mnemonicsExecuted'}, indent=1))
for r, a in agg.items(): print(r, a['cases'], 'equal', a['equal'], 'different', a['different'], 'gaps', a['gaps'])
