#!/usr/bin/env python3
"""diagnose why C2 mint/takeB outer children never succeed: run the outer unlock directly (no outer route), no burn.
usage: python3 -I harness/diag_c2.py <tree/out> <raw dir> <block>"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clib
from clib import NAT, parse, run_many
OUTD, RAW, BLOCK = sys.argv[1:4]
clib.init(OUTD, RAW + "/diag_c2.jsonl")
SETUP = [("tokmint", 10**6), ("unlock", [("sync", 0), ("settle", 5000 * NAT), ("mint", 0, 5000 * NAT),
         ("sync", 1), ("toksend", 4000), ("settle", 0), ("mint", 1, 4000)])]
INNER = {"burn": (("burn", 0, 100 * NAT), [("clear", 0, 100 * NAT)]),
         "mint": (("mint", 0, 50 * NAT), [("sync", 0), ("settle", 50 * NAT), ("clear", 0, 50 * NAT)]),
         "takeB": (("take", 0, 1, 5 * NAT), [("sync", 0), ("settle", 5 * NAT), ("clear", 0, 5 * NAT)])}
progs = []
for k in INNER:
    iv = ("via", 0, 100_000, ("child", [INNER[k][0], ("fin", 32768, 300)]))
    cb = [("mark", 10), iv, ("mark", 11)] + INNER[k][1] + [("fin", 81920, 0)]
    progs.append(SETUP + [("mark", 1), ("limit", 420_000, ("unlock", cb)), ("mark", 2)])
rs, ans = run_many(progs, BLOCK, tag="diag")
def show(items, ind=""):
    for it in items:
        if it["k"] == "mark":
            print(ind, "mark", it["id"], "count", it["d"][1], "delta(A,nat)", it["d"][4], "synced", hex(it["d"][2]))
        elif it["k"] == "act":
            print(ind, "act op", hex(it["op"]), "ok", it["ok"], "head", hex(it["head"]))
        else:
            print(ind, "via ok", it["ok"], "success", it["success"], "len", it["len"], "cost", it["gasAfter"])
        if it.get("child"):
            show(it["child"], ind + "    ")
for k, r in zip(INNER, rs):
    print("==", k)
    show(parse(r["raw"], 0)[0])
