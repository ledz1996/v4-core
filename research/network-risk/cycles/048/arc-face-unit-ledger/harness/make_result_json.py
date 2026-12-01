#!/usr/bin/env python3
"""Assembles RESULT.json from the files under results/ (cycle 48, arc-face-unit-ledger).
Run: python3 -I harness/make_result_json.py"""
import glob, json, os, re

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = lambda f: json.load(open(os.path.join(W, "results", f)))


def z3_rows():
    rows = {}
    for f in sorted(glob.glob(os.path.join(W, "results", "z3_*.json"))):
        for r in json.load(open(f)):
            if r["check"] == "bmc":
                key = (r["K"], r["u"], r["prop"], r.get("fault"), bool(r.get("single_account")))
                rows[key] = {"K": r["K"], "u": r["u"], "prop": r["prop"], "fault": r.get("fault"),
                             "one_account": bool(r.get("single_account")), "result": r["result"],
                             "seconds": r["seconds"], "trace": r.get("trace_text"), "net": r.get("replay_net")}
    for f in glob.glob(os.path.join(W, "results", "z3_run_*.log")):  # jobs stopped before their json was written
        for line in open(f):
            if line.startswith("{"):
                r = json.loads(line)
                key = (r["K"], r["u"], r["prop"], r.get("fault"), bool(r.get("single_account")))
                rows.setdefault(key, {"K": r["K"], "u": r["u"], "prop": r["prop"], "fault": r.get("fault"),
                                      "one_account": bool(r.get("single_account")), "result": r["result"],
                                      "seconds": r["seconds"], "trace": r.get("trace_text"), "net": r.get("replay_net")})
    return [rows[k] for k in sorted(rows, key=lambda k: (k[3] or "", k[4], k[0], k[1], k[2]))]


def forge(f):
    t = open(os.path.join(W, "results", f)).read()
    return {"file": "results/" + f, "pass": len(set(re.findall(r"^\[PASS\] (\w+)", t, re.M))),
            "fail": len(set(re.findall(r"^\[FAIL.*\] (test\w+)\(", t, re.M)))}


price = R("price.json")
lean = R("live_lean.json")
out = {
    "unit": "arc-face-unit-ledger", "cycle": 48,
    "invariant_break_one_sentence": (
        "On Arc (5042) unmodified src/PoolManager.sol sync/_settle/take credit a native push of d < 1e12 wei as one "
        "whole unit of the USDC face 0x3600..0000, so each settle takes up to 999,999,999,999 wei of other users' "
        "backing (invariants 2 and 3; known from cycle 47); it is bounded below one face unit per settle and per "
        "push and costs the attacker at least 387 times the take at the base fee floor in force (20 gwei)."),
    "inherited_files": "none: the work directory was empty; cycle-47 V1ArcFace.t.sol and V1Actors.sol were copied unchanged and re-run",
    "src_lines": ["src/PoolManager.sol:279-288 sync", "src/PoolManager.sol:291-297 take", "src/PoolManager.sol:300-307 settle/settleFor",
                  "src/PoolManager.sol:349-365 _settle", "src/types/Currency.sol:40-96", "src/libraries/CurrencyReserves.sol:15-38"],
    "model": {"file": "harness/ledger_model.py", "z3": z3_rows(), "induction": R("z3_induct.json")},
    "differential_forge": {
        "faithful": forge("forge_ledger_faithful.txt"), "cases": json.load(open(os.path.join(W, "results", "cases_summary_ledger.json"))),
        "faults": {f: forge("forge_ledger_fault_%s.txt" % f) for f in
                   ("ceil", "no_reset", "stale_reserves", "value_with_face", "double_id", "take_face_1wei")},
        "pm_mutant_no_reset": forge("forge_ledger_pm_mutant_no_reset.txt"),
        "edge": forge("forge_ledger_edge.txt"), "edge_on_mutant": forge("forge_ledger_edge_pm_mutant.txt"),
        "solver_traces": forge("forge_solver_traces.txt"), "cycle47_tests_replayed": forge("forge_v1arcface_replay.txt"),
        "lean_local": forge("forge_lean_local.txt")},
    "differential_live": {k: R("live_ledger_%s.json" % k) for k in
                          ("live_seq", "live_traces", "live_seq_fault_ceil", "live_seq_fault_take_face_1wei",
                           "live_seq_fault_double_id", "live_seq_celo_unit1", "live_seq_celo_wrong_unit")},
    "equal_unit_faces": R("equal_unit_faces.json"),
    "price": price, "lean_rounds_live": lean, "protocol_config": R("protocol_config.json"),
    "entry_points": {k: v for k, v in R("entry_points.json").items()}, "face_code": R("face_code.json"),
    "arc_node": {"repository": "https://github.com/circlefin/arc-node", "commit": "6e764023ee6515fe70573e123ed2db912a7207b4",
                 "excerpts": "src/arc-node/"},
    "seeds": {"forge_sequences": 48, "arc_live": 4801, "celo_live": 4803, "entry_points_random_balances": 4802},
    "z3_not_finished": ["K=8, u=1e12, Ppush, two accounts: stopped after about 9 minutes, no result",
                        "K=9, u=1e12, Ppush, one account: unknown (timeout 1500 s)"],
    "not_covered": [
        "fee history is a 25% sample (every fourth 1024-block window), not every block",
        "Ppush with u = 1e12 bounded to depth 7 only (see z3_not_finished); the psi lemma covers any depth",
        "no pool operations and only two attacker accounts in the model",
        "surplus of the live Arc manager (balance minus entitlements) not measured",
        "Polygon, Optimism, Zora faces probed for balanceOf and transfer only",
        "validator paying fees to itself (operator) not pursued"],
}
json.dump(out, open(os.path.join(W, "RESULT.json"), "w"), indent=1)
print("wrote RESULT.json", os.path.getsize(os.path.join(W, "RESULT.json")))
