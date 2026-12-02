#!/usr/bin/env python3
"""Collects the result files of this unit into results/summary.json.
usage: python3 -I harness/summarize.py <results dir>"""
import json, re, sys
RES = sys.argv[1]
def load(n):
    return json.load(open(RES + "/" + n))
out = {}
tot = {"cases": 0, "casesWithViolation": 0, "viaRecords": 0, "viaReportedSuccess": 0, "viaReportedFailure": 0,
       "localRuleChecksOnVia": 0, "localRuleChecks": 0, "twinCompared": 0, "digestsComparedWithTwin": 0}
for g in ("A", "B1", "B2", "B3", "C", "C2"):
    d = load("step2_%s.json" % g)
    out["step2_" + g] = {"block": d["block"], **d["summary"]}
    for k in tot:
        tot[k] += d["summary"].get(k, 0)
    for k in ("boundaries", "series"):
        if k in d:
            out["step2_" + g][k] = d[k]
out["step2_total_unmodified_manager"] = tot
for g in ("A", "C"):
    d = load("step2_%s_7702designator.json" % g)
    out["step2_%s_7702designator" % g] = {"block": d["block"], **d["summary"]}
d = load("step2_NC.json")
out["step2_NEGCTL_broken_manager"] = {"block": d["block"], **d["summary"],
                                      "perCase": {f["name"]: [v["rule"] for v in f["viol"]] for f in d["findings"]},
                                      "detail": [f["viol"] for f in d["findings"] if f["viol"]]}
# B1 regimes
d = load("step2_B1.json")
rows = {}
for f in d["findings"]:
    m = re.match(r"B1/(\w+)/e(\d)/G(\d+)/n(\d+)/burnTo(\d+)", f["name"])
    k, e, g, n, bt = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))
    v = f["via"][0]
    key = "%s entry%d burnTo%d sweep-%s" % (k, e, bt, "n(G=320000)" if g == 320000 and not (n == 65536 and e in (1, 4, 5)) else "G(n=65536)")
    rows.setdefault(key, []).append((n if "sweep-n" in key else g, v[2], v[3]))
reg = {}
for key in sorted(rows):
    runs = []
    for x, ok, su in sorted(set(rows[key])):
        kk = "routeReturned=%d childReportedSuccess=%d" % (ok, su)
        if runs and runs[-1][0] == kk:
            runs[-1][2] = x
        else:
            runs.append([kk, x, x])
    reg[key] = runs
out["step2_B1_regimes"] = reg
g = load("gasmodel.json")
out["gasmodel"] = g
s1 = load("step1.json")
out["step1"] = {"block": s1["block"], "attempts": s1["attempts"],
                "identity": {k: s1["identity"][k] for k in ("rows", "harnessFailures", "outcomes", "anyLegReturnedOk")} | {"counterexamples": len(s1["identity"]["counterexamples"])},
                "identityVictimBatchesX": {k: s1["identityVictimBatchesX"][k] for k in ("rows", "harnessFailures", "outcomes")} | {"counterexamples": len(s1["identityVictimBatchesX"]["counterexamples"])},
                "noVictimCall": {k: s1["noVictimCall"][k] for k in ("rows", "harnessFailures", "outcomes")} | {"counterexamples": len(s1["noVictimCall"]["counterexamples"])},
                "NEGCTL_evilMulticall3From": {k: s1["NEGCTL_evilMulticall3From"][k] for k in ("rows", "rowsReportingVictimMovedOrAttackerGain", "harnessFailures", "byPayload")},
                "NEGCTL_evilMulticall3From_noVictimCall": s1["NEGCTL_evilMulticall3From_noVictimCall"],
                "ruleAccepted": s1["ruleAccepted"], "positiveControlsAndValue": s1["positiveControlsAndValue"]}
ex = {}
for e in s1["NEGCTL_evilMulticall3From"]["examples"]:
    p = e["what"].split("-> ")[1]
    if p not in ex and "by CALL" in e["what"] and "aggregate ->" not in p:
        ex[p] = e
out["step1"]["NEGCTL_examples_onePerPayload"] = ex
s3 = load("step3.json")
out["step3"] = s3
json.dump(out, open(RES + "/summary.json", "w"), indent=1, default=str)
print(json.dumps({k: v for k, v in out.items() if k not in ("gasmodel", "step3", "step1")}, indent=1, default=str)[:6000])
