"""Branch-directed case selection.

For every site generator (sites.py) sample operands inside the src/ reachability bounds, evaluate the probe
function on the exact reference and on the port of every engine kernel, record which implementation branches
(tags) each kernel takes, and keep representatives for every (kernel, tag, site).  A port result that differs
from the exact reference is a predicted engine divergence and is reported immediately.

usage: python3 -I select_cases.py [samples_per_generator] [seed] [keep_per_tag]
writes ../results/cases.json and ../results/branch_coverage.json
"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ref, kernels, sites
import ruint_port as R
import monad_port as Mo

NS = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 47047
KEEP = int(sys.argv[3]) if len(sys.argv) > 3 else 2
KS = [kernels.Ruint("1.18.0", "revm"), kernels.Ruint("1.20.0", "revm"), kernels.Ruint("1.21.1", "evm2", True),
      kernels.Ruint("1.21.1", "evm2", False), kernels.Monad()]


def run_kernel(k, sig, args):
    R.TRACE.clear()
    Mo.TRACE.clear()
    ref.KERN = k
    ops = []
    ref.OPLOG = ops
    try:
        res = ref.expect(sig, args)
    except AssertionError as e:      # a violated condition-of-use inside a port (would be UB / #DE in the engine)
        res = ("port-assert", str(e))
    finally:
        ref.KERN = ref.Exact
        ref.OPLOG = None
    return res, set(R.TRACE) | set(Mo.TRACE), ops


def main():
    rng = random.Random(SEED)
    cover = {}      # (kernel, tag) -> {site: count}
    kept = {}       # (kernel, tag, gen) -> [case index]
    cases = []
    diverge = []
    opcount = {}
    for g in sites.GENS:
        for _ in range(NS):
            site, sig, args = g(rng)
            exp = ref.expect(sig, args)
            keep = False
            tagrec = {}
            for k in KS:
                res, tags, ops = run_kernel(k, sig, args)
                for op, _, _ in ops:
                    opcount[(k.name, op)] = opcount.get((k.name, op), 0) + 1
                if res != exp:
                    diverge.append({"kernel": k.name, "sig": sig, "args": [str(a) for a in args], "exact": exp, "port": res})
                    keep = True
                tagrec[k.name] = sorted(tags)
                for t in tags:
                    cover.setdefault((k.name, t), {}).setdefault(site, 0)
                    cover[(k.name, t)][site] += 1
                    lst = kept.setdefault((k.name, t, g.__name__), [])
                    if len(lst) < KEEP:
                        lst.append(len(cases))
                        keep = True
            if keep or rng.random() < 0.01:
                cases.append({"site": site, "gen": g.__name__, "sig": sig, "args": [str(a) for a in args],
                              "expect": list(exp), "tags": tagrec})
    out = {"seed": SEED, "samples_per_generator": NS, "generators": [g.__name__ for g in sites.GENS],
           "kernels": [k.name for k in KS], "cases": cases, "port_divergences": diverge}
    json.dump(out, open("../results/cases.json", "w"))
    cov = {}
    for (kn, t), d in sorted(cover.items()):
        cov.setdefault(kn, {})[t] = d
    json.dump({"seed": SEED, "coverage": cov, "kernel_op_calls": {"%s|%s" % k: v for k, v in sorted(opcount.items())}},
              open("../results/branch_coverage.json", "w"), indent=1)
    print("generators", len(sites.GENS), "samples each", NS, "seed", SEED)
    print("selected cases", len(cases), "port divergences", len(diverge))
    for d in diverge[:10]:
        print("  DIVERGENCE", json.dumps(d)[:400])
    for kn in cov:
        print(kn, len(cov[kn]), "tags:", " ".join(sorted(cov[kn])))


main()
