#!/usr/bin/env python3
"""cycle 051 negative control 1: the planted manager (tree2 = src/PoolManager.sol + poke(bytes32,bytes32) that tstores
any slot). Right after an S1 window route (child succeeded, completion OOG, rolled back) it writes
CURRENCY_SLOT = T and RESERVES_OF_SLOT = R - a: exactly what the route's successful child had written before the
rollback, i.e. what a rollback that missed the TSTORE journal entries would leave. S3 must then credit a and the judge
must flag L, T, C (and V: attacker token value above start).

Also stored: the planted manager without pokes and the unmodified manager with the poke calls (they fail): both pass.
usage: python3 -I harness/nc.py <tree/out> <tree2/out> <raw> <results> <entry> <G> <n> <scanLo> <scanHi> <block>
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clib  # noqa: E402
from clib import parse, run_many, twin_limited  # noqa: E402
from runner import top_via  # noqa: E402
from shapes import prog, CURRENCY_SLOT, RESERVES_OF_SLOT, TOKEN_UNITS_R, A_AMT  # noqa: E402
import addrs  # noqa: E402

OUTD, OUT2, RAW, RES, E, G, N, LO, HI, BLOCK = sys.argv[1:11]
E, G, N, LO, HI = int(E), int(G), int(N), int(LO), int(HI)
clib.init(OUTD, RAW + "/nc_e%d.jsonl" % E)
TOKI = int(addrs.TOK, 16)
POKES = [(CURRENCY_SLOT, TOKI), (RESERVES_OF_SLOT, TOKEN_UNITS_R - A_AMT)]


def rt(raw):
    it = parse(raw, 0)[0]
    v = top_via(it, E, G)
    return it, [v["ok"], v["success"], v["gasAfter"], v["len"]]


def main():
    bts = list(range(LO, HI + 1, 50))
    pts = {}
    for i in range(0, len(bts), 10):
        rs, ans = run_many([prog("S1", E, G, N, bt) for bt in bts[i:i + 10]], BLOCK, pm_out=OUT2, tag="nc-scan")
        assert rs is not None, ans
        for bt, r in zip(bts[i:i + 10], rs):
            pts[bt] = rt(r["raw"])[1]
    H = pts[bts[0]]
    star = min(bt for bt in bts if pts[bt][0] == 0 and pts[bt][2] > G)
    sig = pts[max(bt for bt in bts if bt < star)]
    assert sig != H and sig[1] == 0, (sig, H)
    win = [bt for bt in bts if pts[bt] == sig and bt < star]
    mid = win[len(win) // 2]
    stored = []
    for name, pm_out, pk in (("NC/poke-manager/pokes-after-window-route", OUT2, POKES),
                             ("NC/poke-manager/no-pokes", OUT2, []),
                             ("NC/unmodified-manager/poke-calls-fail", None, POKES)):
        p = prog("S1", E, G, N, mid, pk)
        rs, ans = run_many([p], BLOCK, pm_out=pm_out, tag=name)
        assert rs is not None, ans
        it, r = rt(rs[0]["raw"])
        tp = twin_limited(p, it)
        ts, ans = run_many([tp], BLOCK, pm_out=pm_out, tag=name + "-twin")
        assert ts is not None, ans
        stored.append({"name": name, "burnTo": mid, "region": "window", "inWindow": True, "route": r, "prog": p,
                       "case": {"ok": rs[0]["ok"], "len": rs[0]["len"], "raw": [hex(x) for x in rs[0]["raw"]]},
                       "twinProg": tp, "twin": {"ok": ts[0]["ok"], "len": ts[0]["len"],
                                                "raw": [hex(x) for x in ts[0]["raw"]]}})
    out = {"series": "NC:S1:e%d:%d:%d" % (E, G, N), "shape": "S1", "entry": E, "G": G, "n": N, "block": BLOCK,
           "tok": addrs.TOK, "R": TOKEN_UNITS_R, "a": A_AMT, "Wsig": None, "plantedScan": pts, "plantedSig": sig,
           "plantedH": H, "chosenBurnTo": mid, "stored": stored}
    json.dump(out, open(RES + "/nc_poke_e%d.json" % E, "w"), indent=0, default=str)
    print(json.dumps({"H": H, "sig": sig, "window(step50)": [win[0], win[-1]], "mid": mid,
                      "routes": [(s["name"], s["route"]) for s in stored]}))


main()
