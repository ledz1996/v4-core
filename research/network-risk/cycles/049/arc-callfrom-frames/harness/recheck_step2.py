#!/usr/bin/env python3
"""cycle 049 / arc-callfrom-frames: offline re-check of the stored step-2 case records (no RPC).
Per case: recorded violations empty; attacker value at the end <= value after setup in both currencies;
counts of via records with reported failure. NC file must show violations (planted control).
usage: python3 -I harness/recheck_step2.py <workdir>"""
import json, sys
W = sys.argv[1]
out = {}
for g in ("A", "B1", "B2", "B3", "C", "C2", "NC"):
    r = json.load(open("%s/results/step2_%s.json" % (W, g)))
    f = r["findings"]
    n = len(f); viol = [c["name"] for c in f if c.get("viol")]
    up = [c["name"] for c in f if "valueEnd" in c and any(e > s for e, s in zip(c["valueEnd"], c["valueStart"]))]
    viaFail = sum(1 for c in f for v in c.get("via", []) if v[3] == 0)
    viaOk = sum(1 for c in f for v in c.get("via", []) if v[3] == 1)
    out[g] = {"block": r["block"], "cases": n, "casesWithRecordedViolation": len(viol), "casesAttackerValueUp": len(up),
              "viaChildFailed": viaFail, "viaChildOk": viaOk, "examples": (viol + up)[:3],
              "summaryCases": r["summary"]["cases"]}
json.dump(out, open(W + "/results/recheck_step2.json", "w"), indent=1)
print(json.dumps(out, indent=1))
