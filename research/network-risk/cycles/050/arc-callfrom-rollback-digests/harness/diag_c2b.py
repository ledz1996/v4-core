#!/usr/bin/env python3
"""diagnose C2 mint/takeB under the outer CallFrom route: G 3,000,000 and G 420,000, no burn; plus callbacks that
only settle with value. usage: python3 -I harness/diag_c2b.py <tree/out> <raw dir> <block>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clib
from clib import NAT, parse, run_many
OUTD, RAW, BLOCK = sys.argv[1:4]
clib.init(OUTD, RAW + "/diag_c2b.jsonl")
SETUP = [("tokmint", 10**6), ("unlock", [("sync", 0), ("settle", 5000 * NAT), ("mint", 0, 5000 * NAT),
         ("sync", 1), ("toksend", 4000), ("settle", 0), ("mint", 1, 4000)])]
iv = lambda op: ("via", 0, 100_000, ("child", [op, ("fin", 32768, 300)]))
cbs = {
 "mint-full": [("mark", 10), iv(("mint", 0, 50 * NAT)), ("mark", 11), ("sync", 0), ("settle", 50 * NAT), ("clear", 0, 50 * NAT)],
 "settle-value-only": [("sync", 0), ("settle", 5 * NAT), ("clear", 0, 5 * NAT)],
 "settle-zero-value": [("sync", 0), ("settle", 0)],
 "burn-full": [("mark", 10), iv(("burn", 0, 100 * NAT)), ("mark", 11), ("clear", 0, 100 * NAT)],
}
progs, names = [], []
for G in (3_000_000, 420_000):
    for k, cb in cbs.items():
        for n in (0, 81920):
            progs.append(SETUP + [("mark", 1), ("via", 0, G, ("unlock", cb + [("fin", n, 0)])), ("mark", 2)])
            names.append("G%d/%s/n%d" % (G, k, n))
def show(items, ind=""):
    for it in items:
        if it["k"] == "act":
            print(ind, "act op", hex(it["op"]), "ok", it["ok"], "head", hex(it["head"]))
        elif it["k"] == "via":
            print(ind, "via gas", it["gas"], "ok", it["ok"], "success", it["success"], "len", it["len"], "head", clib.word(it["head"])[:16], "cost", it["gasAfter"])
        if it.get("child"):
            show(it["child"], ind + "    ")
for i in range(0, len(progs), 8):
    rs, ans = run_many(progs[i:i + 8], BLOCK, tag="diag-b")
    assert rs, ans
    for nm, r in zip(names[i:i + 8], rs):
        print("==", nm)
        it = parse(r["raw"], 0)[0]
        show([x for x in it if x["k"] == "via"])
