#!/usr/bin/env python3
"""print, per stored case, route record, mark 1/2/3 syncedCurrency, reserves, tok(PM), and S3 credit.
usage: python3 -I harness/show.py <file> [region ...]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge  # noqa: E402
d = json.load(open(sys.argv[1]))
regs = sys.argv[2:]
for c in d["stored"]:
    if regs and c.get("region") not in regs:
        continue
    for side in ("case", "twin"):
        f = judge.decode(c[side]["raw"])
        top = {x[1]: x[2] for x in f if judge.is_mark(x)}
        print(side, c.get("region"), c["burnTo"], c.get("route"),
              ["m%d cur=%s res=%d tokPM=%d tokA=%d" % (m, hex(top[m][2]), top[m][3], top[m][17], top[m][18]) for m in (1, 2, 3) if m in top],
              "C", judge.rule_C(f))
