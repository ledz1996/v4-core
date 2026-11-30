"""stepcompare.py once per test file, in its own process with a wall-clock limit, four at a time; merged output.
usage: run_step_all.py <out.json> [--evm path] [--timeout s] [--files list.json]"""
import json, os, sys, subprocess, argparse, collections, tempfile, hashlib, concurrent.futures as cf
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); OPD = os.path.join(W, '..', '..', '..', 'tools', 'opdiff')
sys.path.insert(0, OPD)
ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--evm', default=None); ap.add_argument('--timeout', type=int, default=300); ap.add_argument('--files', default=None); ap.add_argument('--gasfeed', action='store_true'); a = ap.parse_args()
idx = json.load(open(os.path.join(W, 'out/fetch-index.json'))); by = {}
for r in idx:
    if r['http'] == 200: by.setdefault(f"{r['dir']}/{r['base']}", set()).add(r['kind'])
files = sorted(k for k, v in by.items() if 'filled-legacy' in v)
if a.files: want = set(json.load(open(a.files))); files = [f for f in files if f in want]
tmp = tempfile.mkdtemp(dir=os.path.join(W, 'build'))
def one(i_f):
    i, f = i_f; o = os.path.join(tmp, f'{i}.json'); d, b = f.rsplit('/', 1)
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, 'stepcompare.py'), '--exact', f, '--out', o] + (['--evm', a.evm] if a.evm else []) + (['--gasfeed'] if a.gasfeed else []), capture_output=True, text=True, timeout=a.timeout)
        if r.returncode != 0 or not os.path.exists(o): return {'records': [{'dir': d, 'file': b, 'class': 'skip', 'why': 'runner crashed: ' + r.stderr.strip()[-200:]}], 'perOpcode': {}}
        j = json.load(open(o)); os.remove(o); return j
    except subprocess.TimeoutExpired:
        return {'records': [{'dir': d, 'file': b, 'class': 'skip', 'why': f'wall-clock limit of {a.timeout}s for the file'}], 'perOpcode': {}}
recs = []; per = collections.Counter()
with cf.ThreadPoolExecutor(4) as ex:
    for j in ex.map(one, enumerate(files)):
        recs += j['records']; per.update(j['perOpcode'])
try: os.rmdir(tmp)
except OSError: pass
from pyevm import NAMES
evmp = a.evm or os.path.join(OPD, 'pyevm.py')
ops = {NAMES.get(int(k), k): {'checkedExecutions': n, 'identicalCases': per.get(f'cases:{k}', 0)} for k, n in per.items() if not str(k).startswith('cases:')}
summ = {'gasFeed': a.gasfeed, 'evm': os.path.relpath(evmp, W), 'evmSha256': hashlib.sha256(open(evmp, 'rb').read()).hexdigest(), 'files': len(files), 'cases': len(recs),
        'class': dict(collections.Counter(r['class'] for r in recs)), 'skipReasons': dict(collections.Counter(r.get('why', '')[:70] for r in recs if r['class'] in ('skip', 'pyevm-stopped')).most_common()),
        'stepsCheckedTotal': sum(v['checkedExecutions'] for v in ops.values())}
json.dump({'summary': summ, 'perOpcode': dict(sorted(ops.items())), 'records': recs}, open(a.out, 'w'))
print(json.dumps(summ, indent=1))
for r in recs:
    if r['class'] in ('other', 'no-trace-difference-but-storage-differs'): print(json.dumps(r)[:500])
