#!/usr/bin/env python3
"""cycle 051 S2: a direct PM.sync(T) route (Multicall3From / Memo -> CallFrom -> PM.sync(T)) with the route cap G
swept. Maps (ok, success, cost, len) over G, then stores full-digest cases + twins for every G in the given list.

usage: python3 -I harness/s2.py <tree/out> <raw> <results> <entry> scan <lo> <hi> <step> <block>
       python3 -I harness/s2.py <tree/out> <raw> <results> <entry> store <lo> <hi> <step> <block>
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clib  # noqa: E402
from clib import parse, twin_limited  # noqa: E402
from runner import Runner, PointCache, top_via  # noqa: E402
from shapes import prog, TOKEN_UNITS_R, A_AMT  # noqa: E402
import addrs  # noqa: E402

OUTD, RAW, RES, E, MODE, LO, HI, ST, BLOCK = sys.argv[1:10]
E, LO, HI, ST = int(E), int(LO), int(HI), int(ST)
TAG = "S2_e%d" % E
clib.init(OUTD, RAW + "/s2_%s.jsonl" % TAG)
R = Runner(BLOCK, 20)
C = PointCache(RES + "/pts_%s_%s.json" % (TAG, BLOCK))
mk = lambda g: prog("S2", E, g)  # noqa: E731
gs = list(range(LO, HI + 1, ST))
if MODE == "scan":
    pts = C.sweep(R, mk, gs, E, lambda g: g, "s2scan")
    prev = "x"
    for g in sorted(pts):
        if pts[g] != prev:
            print(g, pts[g])
        prev = pts[g]
    print("requests", R.requests)
else:
    cases = R.run([mk(g) for g in gs], "s2store")
    items = [parse(c["raw"], 0)[0] for c in cases]
    tprogs = [twin_limited(mk(g), it) for g, it in zip(gs, items)]
    twins = R.run(tprogs, "s2twin")
    stored = []
    for g, c, it, tp, t in zip(gs, cases, items, tprogs, twins):
        v = top_via(it, E, g)
        stored.append({"name": "%s/G%d" % (TAG, g), "burnTo": 0, "G": g, "region": "s2", "inWindow": False,
                       "route": [v["ok"], v["success"], v["gasAfter"], v["len"]], "prog": mk(g),
                       "case": {"ok": c["ok"], "len": c["len"], "raw": [hex(x) for x in c["raw"]]},
                       "twinProg": tp, "twin": {"ok": t["ok"], "len": t["len"], "raw": [hex(x) for x in t["raw"]]}})
    fn = RES + "/s2_%s_%d_%d_%d.json" % (TAG, LO, HI, ST)
    json.dump({"series": TAG, "shape": "S2", "entry": E, "G": None, "block": BLOCK, "tok": addrs.TOK,
               "R": TOKEN_UNITS_R, "a": A_AMT, "ruleC": True, "stored": stored}, open(fn, "w"), indent=0)
    print("stored", len(stored), fn, "requests", R.requests)
