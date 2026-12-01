# 64-bit negative control with z3 on the concrete Knuth windows of the final operand set:
# for every recorded iteration that takes the add-back branch, the right model must give floor(U/D) (UNSAT of !=)
# and the model with the add-back removed must give a wrong digit (UNSAT of ==).
# usage: python3 z3_negctl_w64.py <cases.jsonl> <out.json> [max_windows]
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z3 import *
import probe, evm, u256go as G, z3knuth
cases = [json.loads(l) for l in open(sys.argv[1])]
MAXW = int(sys.argv[3]) if len(sys.argv) > 3 else 400
def parse(c):
    return [a if isinstance(a, bool) else ([int(x) for x in a] if isinstance(a, list) else int(a)) for a in c['args']]
ops = evm.GoOps('v132', 'bor')
wins = {}
for c in cases:
    if not any('add_back' in t and 'no_add_back' not in t for t in c['tags_bor_v132']):
        continue
    G.WINDOWS = []
    probe.model(c['fn'], parse(c), ops)
    for d, u in G.WINDOWS:
        n = len(d)
        # keep only iterations that really take the add-back (qc*d > window), decided with exact integers
        D = sum(x << (64 * i) for i, x in enumerate(d)); U = sum(x << (64 * i) for i, x in enumerate(u))
        q = U // D
        dh = d[-1]; u2, u1, u0 = u[n], u[n - 1], u[n - 2]
        if u2 >= dh:
            qc = (1 << 64) - 1
        else:
            qc = ((u2 << 64) | u1) // dh; rhat = ((u2 << 64) | u1) % dh
            if qc * d[n - 2] > ((rhat << 64) | u0):
                qc -= 1
        if qc * D > U:
            wins.setdefault(n, []).append((c['id'], c['gen'], d, u))
    G.WINDOWS = None
out = {'windows_with_add_back': {str(n): len(v) for n, v in wins.items()}, 'checked': {}, 'failures': []}
for n, lst in wins.items():
    right = z3knuth.step(n, 64, form='div', pfx='r')
    wrong = z3knuth.step(n, 64, form='div', addback=False, pfx='w')
    okc = 0
    for (cid, gen, d, u) in lst[:MAXW]:
        s = Solver()
        for mdl in (right, wrong):
            s.add(*[mdl['d'][i] == d[i] for i in range(n)], *[mdl['u'][i] == u[i] for i in range(n + 1)])
        s.push(); s.add(right['pre'], right['qf'] != right['q_true']); r1 = str(s.check()); s.pop()
        s.push(); s.add(wrong['pre'], wrong['need_back'], wrong['qf'] == wrong['q_true']); r2 = str(s.check()); s.pop()
        s.push(); s.add(wrong['pre'], wrong['need_back'], wrong['qf'] != wrong['q_true']); r3 = str(s.check()); s.pop()
        if (r1, r2, r3) == ('unsat', 'unsat', 'sat'):
            okc += 1
        else:
            out['failures'].append({'case': cid, 'gen': gen, 'n': n, 'right_wrong_digit': r1, 'faulty_still_right': r2, 'faulty_wrong': r3})
    out['checked'][str(n)] = {'windows': min(len(lst), MAXW), 'right_model_exact_and_fault_exposed': okc,
                              'cases': len(set(x[0] for x in lst[:MAXW])), 'generators': sorted(set(x[1] for x in lst[:MAXW]))[:20]}
json.dump(out, open(sys.argv[2], 'w'), indent=1)
print(json.dumps(out, indent=1)[:2500])
