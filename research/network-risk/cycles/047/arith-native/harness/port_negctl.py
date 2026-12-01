"""Negative control for the port-vs-exact comparison (select_cases.py): plant a fault in a kernel port and show the
same comparison reports divergences inside the src/ operand domains.
  plant 1: Monad knuth_div without the add-back correction (uint256.hpp:792-801 removed)
  plant 2: ruint div_3x2 without the first quotient decrement (small.rs div_3x2_mg10 'if r.high >= q.low')
usage: python3 -I port_negctl.py [samples] [seed]"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ref, kernels, sites
import ruint_port as R

N = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 47047


def count(kern):
    rng = random.Random(SEED)
    bad, first = 0, None
    for g in (sites.gen_amount0_raw, sites.gen_div_roundup, sites.gen_next_from_amount0, sites.gen_sqrt_at_tick):
        for _ in range(N):
            site, sig, args = g(rng)
            exp = ref.expect(sig, args)
            ref.KERN = kern
            try:
                got = ref.expect(sig, args)
            except AssertionError as e:
                got = ("port-assert", str(e))
            finally:
                ref.KERN = ref.Exact
            if got != exp:
                bad += 1
                first = first or {"sig": sig, "args": [str(a) for a in args], "exact": exp, "planted": got}
    return bad, first


out = {}
out["monad unplanted"] = count(kernels.Monad())
out["monad knuth without add-back"] = count(kernels.Monad(plant="no_add_back"))
orig = R.div_3x2_mg10


def planted_3x2(u21, u0, d, v):
    q = (R.high(u21) * v + u21) & R.M128
    r1 = (R.low(u21) - R.high(q) * R.high(d)) & R.M64
    t = R.low(d) * R.high(q)
    r = (R.join(r1, u0) - t - d) & R.M128
    q1 = (R.high(q) + 1) & R.M64
    if r >= d:
        q1 = (q1 + 1) & R.M64
        r = (r - d) & R.M128
    return q1, r


out["ruint 1.20.0 unplanted"] = count(kernels.Ruint("1.20.0", "revm"))
R.div_3x2_mg10 = planted_3x2
out["ruint 1.20.0 div_3x2 without decrement"] = count(kernels.Ruint("1.20.0", "revm"))
R.div_3x2_mg10 = orig
for k, (n, first) in out.items():
    print("%-42s divergences %5d of %d   %s" % (k, n, 4 * N, json.dumps(first)[:260] if first else ""))
json.dump({k: {"divergences": v[0], "samples": 4 * N, "first": v[1]} for k, v in out.items()},
          open("../results/port_negctl.json", "w"), indent=1)
