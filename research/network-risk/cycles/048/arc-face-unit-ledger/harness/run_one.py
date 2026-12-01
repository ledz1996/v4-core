#!/usr/bin/env python3
"""One bounded check: python3 -I run_one.py <K> <u> <prop> [timeout_s]; appends a row to results/z3_single_checks.json"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_model as RM
K, u, prop = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
to = int(sys.argv[4]) * 1000 if len(sys.argv) > 4 else 900000
row = RM.job_bmc(K, u, prop, timeout_ms=to)
p = os.path.join(RM.RES, "z3_single_checks.json")
rows = json.load(open(p)) if os.path.exists(p) else []
rows.append(row)
json.dump(rows, open(p, "w"), indent=1)
print(json.dumps({k: v for k, v in row.items() if k != "trace"}))
