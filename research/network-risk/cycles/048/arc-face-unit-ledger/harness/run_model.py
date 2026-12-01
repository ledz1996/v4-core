#!/usr/bin/env python3
"""Runs the z3 checks of ledger_model.py. Usage: python3 -I run_model.py <job> ...   (see JOBS)"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger_model as M

RES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")


def job_bmc(K, u, prop, fault=None, single=False, timeout_ms=900000):
    t = time.time()
    res, trace = M.bmc(K, u, prop, fault, timeout_ms=timeout_ms, single=single)
    row = {"check": "bmc", "K": K, "u": u, "prop": prop, "fault": fault, "single_account": single, "result": res,
           "seconds": round(time.time() - t, 2)}
    if trace:
        row["trace"] = trace
        row["trace_text"] = M.fmt_ops(trace["ops"])
        # replay the solver trace through the concrete transition function
        _, end = M.run_concrete(trace["B0"], u, [tuple(o) for o in trace["ops"]], fault, trace["sr0"])
        row["replay_net"] = M.attacker_value(end, u)
        row["replay_B_end"] = end["B"]
    return row


def job_induct(u, which, fault=None):
    t = time.time()
    res, wit = M.induct(u, which, fault)
    return {"check": "induct", "u": u, "lemma": which, "fault": fault, "result": res, "witness": wit,
            "seconds": round(time.time() - t, 2)}


def main():
    name = sys.argv[1]
    rows = []
    U = 10**12
    if name == "bmc":  # bmc <K> [unit]
        K = int(sys.argv[2])
        units = (int(sys.argv[3]),) if len(sys.argv) > 3 else (1, U)
        for u in units:
            for prop in ("P", "Pbound", "Ppush", "Q", "R"):
                rows.append(job_bmc(K, u, prop, timeout_ms=1500000))
                print(json.dumps({k: v for k, v in rows[-1].items() if k != "trace"}), flush=True)
                json.dump(rows, open(os.path.join(RES, "z3_%s.partial.json" % "_".join(sys.argv[1:])), "w"), indent=1)
    elif name == "bmc1":  # one attacker account, deeper
        K = int(sys.argv[2])
        for u in (1, U):
            for prop in ("P", "Pbound", "Ppush", "Q", "R"):
                rows.append(job_bmc(K, u, prop, single=True, timeout_ms=1500000))
                print(json.dumps({k: v for k, v in rows[-1].items() if k != "trace"}), flush=True)
    elif name == "controls":
        K = int(sys.argv[2])
        # planted faults: each must turn an UNSAT of the faithful model into SAT
        plan = [(1, "P", "ceil"), (1, "P", "no_reset"), (1, "P", "stale_reserves"), (1, "P", "value_with_face"),
                (1, "P", "double_id"), (U, "Pbound", "double_id"), (U, "Q", "ceil"), (U, "Q", "stale_reserves"),
                (U, "Ppush", "no_reset"), (U, "R", "double_id"), (1, "R", "value_with_face"),
                (U, "Pbound", "take_face_1wei"), (1, "Q", "no_reset")]
        for u, prop, fault in plan:
            rows.append(job_bmc(K, u, prop, fault))
            print(json.dumps({k: v for k, v in rows[-1].items() if k != "trace"}), flush=True)
    elif name == "induct":
        for u in (1, 2, 3, 7, 10, 10**6, U, 10**18):
            for which in ("phi", "psi", "cons"):
                rows.append(job_induct(u, which))
                print(json.dumps(rows[-1]), flush=True)
        for u, which, fault in ((1, "phi", "ceil"), (U, "phi", "ceil"), (1, "psi", "value_with_face"),
                                (U, "psi", "double_id"), (1, "phi", "double_id"), (U, "cons", "take_face_1wei"),
                                (1, "phi", "no_reset"), (U, "psi", "no_reset"), (1, "phi", "stale_reserves"),
                                (U, "psi", "stale_reserves")):
            rows.append(job_induct(u, which, fault))
            print(json.dumps(rows[-1]), flush=True)
    else:
        raise SystemExit("jobs: bmc <K> | bmc1 <K> | controls <K> | induct")
    out = os.path.join(RES, "z3_%s.json" % "_".join(sys.argv[1:]))
    json.dump(rows, open(out, "w"), indent=1)
    print("wrote", out)


if __name__ == "__main__":
    main()
