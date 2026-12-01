# Negative control 2: plant one fault at a time in the Go model and count the cases of the final set whose
# answer changes (= the operand set would have exposed that fault on a live network).
# usage: python3 negctl_faults.py <cases.jsonl> <out.json>
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe, evm, u256go as G
cases = [json.loads(l) for l in open(sys.argv[1])]
def parse(c):
    return [a if isinstance(a, bool) else ([int(x) for x in a] if isinstance(a, list) else int(a)) for a in c['args']]
FAULTS = [('none (control: unmodified model must agree everywhere)', 'bor', 'v132'),
          ('knuth_no_addback', 'bor', 'v132'), ('knuth_no_qhat_dec', 'bor', 'v132'), ('knuth_overflow_qhat_minus1', 'bor', 'v132'),
          ('2by1_no_fix_up', 'bor', 'v132'), ('2by1_no_fix_down', 'bor', 'v132'),
          ('reduce4_max_one_sub', 'bor', 'v132'), ('reduce4_max_zero_sub', 'bor', 'v132'), ('reduce4_no_add_m', 'bor', 'v132'),
          ('recip_no_final_decrement', 'bor', 'v132'),
          ('bor_memo_cmp_top_limb', 'bor', 'v132'), ('bor_memo_cmp_low_limb', 'bor', 'v132'), ('bor_memo_never_refresh', 'bor', 'v132'),
          ('mul_drop_carry2', 'geth', 'v132'), ('sdiv_floor', 'geth', 'v132'), ('smod_sign_of_divisor', 'geth', 'v132'),
          ('srsh_logical', 'geth', 'v132'), ('extend_no_high_fill', 'geth', 'v132'), ('byte_reversed', 'geth', 'v132'),
          ('knuth_no_addback', 'geth', 'v124'), ('srsh_logical', 'geth', 'v124'), ('byte_reversed', 'geth', 'v124')]
out = []
for fault, style, ver in FAULTS:
    G.FAULT.clear()
    if not fault.startswith('none'):
        G.FAULT.add(fault)
    ops = evm.GoOps(ver, style)
    t = time.time(); exposed = 0; bygen = {}; errs = 0; first = None
    for c in cases:
        try:
            k, d = probe.model(c['fn'], parse(c), ops)
        except Exception as e:
            k, d = 'model-exception', repr(e)[:60]; errs += 1
        if [k, d] != c['expect']:
            exposed += 1
            g = c['gen']; bygen[g] = bygen.get(g, 0) + 1
            if first is None:
                first = {'id': c['id'], 'fn': c['fn'], 'args': c['args'], 'expect': c['expect'], 'faulty_model': [k, d]}
    rec = {'fault': fault, 'model': ops.name, 'cases': len(cases), 'cases_exposing_fault': exposed, 'model_exceptions': errs,
           'by_generator': dict(sorted(bygen.items(), key=lambda x: -x[1])[:12]), 'first_exposing_case': first, 'secs': round(time.time() - t)}
    out.append(rec)
    print(json.dumps({k_: rec[k_] for k_ in ('fault', 'model', 'cases_exposing_fault', 'model_exceptions', 'secs')}), flush=True)
    json.dump(out, open(sys.argv[2], 'w'), indent=1)
G.FAULT.clear()
