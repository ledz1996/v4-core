#!/usr/bin/env python3
"""cycle 051 negative control 1 (LOCAL, anvil, no network): the planted manager (tree2: src/PoolManager.sol +
poke(bytes32,bytes32) that tstores any slot). Arc's RPC answered 429 before this control could run there, so it runs
on a local anvil (no fork) with the same Driver, the same S1 child body, the same S3 probe and TAIL. The undone child
is an ordinary reverted frame (Driver op child{unlock{burn(T,a); take(T,A,a); sync(T)}; revert}) instead of an Arc
completion-OOG route; right after it, poke writes CURRENCY_SLOT = T and RESERVES_OF_SLOT = R - a (what a rollback
that missed the child's TSTORE journal entries would leave). Expected: S3 credits a, judge flags L, T, C and V.
Controls in the same file: planted manager without pokes; unmodified manager with the poke calls (they fail).
FACE (Arc native face) is stood in by LocalFace (balance/1e12) so the digest reads work.

usage: python3 -I harness/nc_local.py <tree/out> <tree2/out> <raw> <results> <anvil url>
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rpc as rpcmod  # noqa: E402
import clib  # noqa: E402
from clib import parse, run_many  # noqa: E402
from shapes import SETUP, S3, TAIL, CURRENCY_SLOT, RESERVES_OF_SLOT, TOKEN_UNITS_R, A_AMT  # noqa: E402
import addrs  # noqa: E402

OUTD, OUT2, RAW, RES, URL = sys.argv[1:6]
rpcmod.RPC = URL
clib.init(OUT2, RAW + "/nc_local.jsonl")
face = clib.runtime("LocalFace.sol/LocalFace.json", out=OUT2)[0]
_ov = clib.overrides


def ov(pm_out=None):
    o = _ov(pm_out)
    o[addrs.FACE] = {"code": face}
    return o


clib.overrides = ov
TOKI = int(addrs.TOK, 16)
POKES = [(CURRENCY_SLOT, TOKI), (RESERVES_OF_SLOT, TOKEN_UNITS_R - A_AMT)]
CHILD = ("child", [("unlock", [("burn", 1, A_AMT), ("take", 1, 0, A_AMT), ("sync", 1), ("fin", 0, 0)]), ("revert",)])


def prog(pokes):
    return SETUP + [("mark", 1), CHILD] + [("poke", s, v) for s, v in pokes] + [("mark", 2)] + S3 + TAIL


stored = []
for name, pm_out, pk in (("NC-local/poke-manager/pokes-after-reverted-child", OUT2, POKES),
                         ("NC-local/poke-manager/no-pokes", OUT2, []),
                         ("NC-local/unmodified-manager/poke-calls-fail", OUTD, POKES)):
    p, tp = prog(pk), prog([])
    rs, ans = run_many([p, tp], "latest", pm_out=pm_out, tag=name)
    assert rs is not None, ans
    stored.append({"name": name, "burnTo": 0, "region": None, "inWindow": False, "route": None, "prog": p,
                   "case": {"ok": rs[0]["ok"], "len": rs[0]["len"], "raw": [hex(x) for x in rs[0]["raw"]]},
                   "twinProg": tp, "twin": {"ok": rs[1]["ok"], "len": rs[1]["len"], "raw": [hex(x) for x in rs[1]["raw"]]}})
out = {"series": "NC-local:S1-child-revert", "shape": "S1", "entry": None, "G": None, "block": "anvil latest",
       "tok": addrs.TOK, "R": TOKEN_UNITS_R, "a": A_AMT, "ruleC": True, "stored": stored}
json.dump(out, open(RES + "/nc_local.json", "w"), indent=0)
print("stored", [s["name"] for s in stored])
