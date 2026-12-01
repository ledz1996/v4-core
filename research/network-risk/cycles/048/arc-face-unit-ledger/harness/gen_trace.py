#!/usr/bin/env python3
"""Turns the solver's counterexample traces (results/z3_*.json, faithful model, u = 1e12) into sequence files
for the replay against the compiled PoolManager (forge) and against Arc's real face (live_ledger.py).
Run: python3 -I gen_trace.py <outdir>"""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger_model as M
from gen_cases import Runner, encode, props

WORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
seen, rows = set(), []
for f in sorted(glob.glob(os.path.join(WORK, "results", "z3_*.json"))):
    for r in json.load(open(f)):
        t = r.get("trace")
        if not t or r.get("fault") or r["result"] != "sat":
            continue
        key = json.dumps(t["ops"])
        if key in seen:
            continue
        seen.add(key)
        run = Runner(t["B0"], t["u"])            # synced reserves start at 0 as in a new transaction
        for op in t["ops"]:
            run.apply(tuple(op))
        if run.s["un"]:
            run.apply((M.CLOSE, 0, 0, 0, 0))
        i = len(rows)
        open(os.path.join(out, "seq_%d.bin" % i), "wb").write(encode(run, t["B0"]))
        p = props(run, t["B0"])
        rows.append({"seq": i, "from": os.path.basename(f), "K": r["K"], "prop": r["prop"], "u": t["u"], "B0": t["B0"],
                     "ops": M.fmt_ops(t["ops"]), "solver_net": t["net"], "replay_net": p["net"],
                     "all_ops_ok": all(ok for ok, _ in run.recs), "honest_full": int(run.s["B"] >= t["B0"])})
        assert p["net"] == t["net"], rows[-1]
json.dump(rows, open(os.path.join(out, "summary.json"), "w"), indent=1)
for r in rows:
    print(json.dumps(r))
