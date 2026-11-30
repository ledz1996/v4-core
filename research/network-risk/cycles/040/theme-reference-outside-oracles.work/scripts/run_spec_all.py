"""Run specrun.py once per test file in its own process with a wall-clock limit, four at a time, and merge.
usage: run_spec_all.py <out.json> [--timeout seconds]"""
import json, os, sys, subprocess, argparse, collections, tempfile, concurrent.futures as cf
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..')
ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--timeout', type=int, default=240); a = ap.parse_args()
idx = json.load(open(os.path.join(W, 'out/fetch-index.json'))); by = {}
for r in idx:
    if r['http'] == 200: by.setdefault(f"{r['dir']}/{r['base']}", set()).add(r['kind'])
files = sorted(k for k, v in by.items() if 'filled-legacy' in v)
tmp = tempfile.mkdtemp(dir=os.path.join(W, 'build')); ver = [None]
def one(i_f):
    i, f = i_f; o = os.path.join(tmp, f'{i}.json'); d, b = f.rsplit('/', 1)
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, 'specrun.py'), '--exact', f, '--out', o], capture_output=True, text=True, timeout=a.timeout)
        if r.returncode != 0 or not os.path.exists(o): return [{'dir': d, 'file': b, 'status': 'error', 'why': 'runner crashed: ' + r.stderr.strip()[-300:]}]
        j = json.load(open(o)); os.remove(o); ver[0] = j['specVersion']; return j['records']
    except subprocess.TimeoutExpired:
        return [{'dir': d, 'file': b, 'status': 'timeout', 'why': f'wall-clock limit of {a.timeout}s for the file'}]
recs = []
with cf.ThreadPoolExecutor(4) as ex:
    for r in ex.map(one, enumerate(files)): recs += r
try: os.rmdir(tmp)
except OSError: pass
ran = [r for r in recs if r['status'] == 'ran']
summ = {'specVersion': ver[0], 'files': len(files), 'cases': len(recs), 'status': dict(collections.Counter(r['status'] for r in recs)),
        'ran': len(ran), 'stateRootEqualsFixture': sum(r['rootMatches'] for r in ran), 'stateRootDiffers': sum(not r['rootMatches'] for r in ran),
        'perDir': {d: {'ran': sum(1 for r in ran if r['dir'] == d), 'rootEqual': sum(r['rootMatches'] for r in ran if r['dir'] == d), 'other': sum(1 for r in recs if r['dir'] == d and r['status'] != 'ran')} for d in sorted({r['dir'] for r in recs})}}
json.dump({'summary': summ, 'records': recs}, open(a.out, 'w'))
print(json.dumps(summ, indent=1))
