"""Compare method 1 (litsites.py) and method 2 (litsites2.js) output for one code file. Prints sites and differences."""
import sys, json, subprocess, os
H = os.path.dirname(os.path.abspath(__file__))
def norm(o):
    return {m: {pc: {k: (None if x is None else [int(x['v']), x['push']]) for k, x in v.items()} for pc, v in o[m].items()} for m in o}
p = sys.argv[1]
env = dict(os.environ)
a = norm(json.loads(subprocess.check_output(['python3', H + '/litsites.py', p, '--json'], env=env)))
b = norm(json.loads(subprocess.check_output(['node', H + '/litsites2.js', p])))
d = [(m, pc) for m in a for pc in set(a[m]) | set(b[m]) if a[m].get(pc) != b[m].get(pc)]
print('sites', {m: len(a[m]) for m in a}, 'differences', len(d), d[:10])
