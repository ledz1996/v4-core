# z3 queries on right and deliberately wrong models of the Knuth iteration (small limb width W so that the
# universally quantified statements are decided).  usage: python3 z3_negctl.py <W> <timeout_ms> <out.json>
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z3 import *
import z3knuth
W = int(sys.argv[1]); TMO = int(sys.argv[2]); OUT = sys.argv[3]
res = []
def run(label, n, cons, expect, **kw):
    m = z3knuth.step(n, W, form='div', **kw)
    s = Solver(); s.set('timeout', TMO)
    s.add(m['pre'], *cons(m))
    t = time.time(); r = str(s.check()); dt = round(time.time() - t, 1)
    rec = {'query': label, 'n': n, 'W': W, 'result': r, 'expected': expect, 'ok': r == expect, 'secs': dt}
    if r == 'sat':
        mod = s.model()
        rec['witness'] = {'d': [z3knuth.val(mod, x) for x in m['d']], 'u': [z3knuth.val(mod, x) for x in m['u']],
                          'model_q': z3knuth.val(mod, m['qf']), 'true_q': z3knuth.val(mod, m['q_true'])}
    res.append(rec); print(json.dumps(rec), flush=True)
for n in (2, 3):
    # right model is exact: no input with a wrong quotient digit or remainder
    run('right model: exists input with quotient digit != floor(U/D)', n, lambda m: [m['qf'] != m['q_true']], 'unsat')
    run('right model: exists input with remainder != U mod D', n, lambda m: [m['rem'] != m['r_true']], 'unsat')
    # planted fault 1: add-back removed. (a) the fault is observable, (b) EVERY input that takes the add-back branch exposes it
    run('no-add-back model: exists input with wrong quotient digit', n, lambda m: [m['qf'] != m['q_true']], 'sat', addback=False)
    run('no-add-back model: exists add-back input whose quotient digit is still right', n, lambda m: [m['need_back'], m['qf'] == m['q_true']], 'unsat', addback=False)
    run('no-add-back model: exists add-back input whose remainder is still right', n, lambda m: [m['need_back'], m['rem'] == m['r_true']], 'unsat', addback=False)
    # planted fault 2: the single qhat correction removed -> estimate can be two too large, one add-back is not enough
    run('no-correction model: exists input with wrong quotient digit', n, lambda m: [m['qf'] != m['q_true']], 'sat', qdec=False)
    run('no-correction model: exists input in the (correction and add-back) class that is still right', n,
        lambda m: [UGT(ZeroExt(W, m['qhat0']) * ZeroExt(W, m['d'][n - 2]), Concat(m['rhat'], m['u'][n - 2])), Not(m['overflow']),
                   UGT(ZeroExt(n * W, m['qhat0'] - 1) * ZeroExt(W, m['D']), m['U']), m['qf'] == m['q_true']], 'unsat', qdec=False)
json.dump(res, open(OUT, 'w'), indent=1)
print('all as expected:', all(r['ok'] for r in res))
