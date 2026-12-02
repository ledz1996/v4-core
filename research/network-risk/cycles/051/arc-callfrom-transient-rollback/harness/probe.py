#!/usr/bin/env python3
"""cycle 051 probe: map the route record (ok, success, cost, len) over burnTo for one shape/entry/G/n.
usage: python3 -I harness/probe.py <tree/out> <raw> <results> <shape> <entry> <G> <n> <start> <stop> <step> <block>
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clib  # noqa: E402
from runner import Runner, PointCache  # noqa: E402
from shapes import prog  # noqa: E402

OUTD, RAW, RES, SH, E, G, N, A, Z, S, BLOCK = sys.argv[1:12]
E, G, N, A, Z, S = int(E), int(G), int(N), int(A), int(Z), int(S)
tag = "%s_e%d_%d_%d" % (SH, E, G, N)
clib.init(OUTD, RAW + "/probe_%s.jsonl" % tag)
R = Runner(BLOCK, max(1, min(10, 26_000_000 // (G + 900_000))))
C = PointCache(RES + "/pts_%s_%s.json" % (tag, BLOCK))
pts = C.sweep(R, lambda bt: prog(SH, E, G, N, bt), list(range(A, Z + 1, S)), E, lambda x: G, "probe")
prev = "x"
for bt in sorted(pts):
    if pts[bt] != prev:
        print(bt, pts[bt])
    prev = pts[bt]
print("requests", R.requests)
