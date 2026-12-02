#!/usr/bin/env python3
"""cycle 050 negative control 1: the planted poke-tstore manager (tree2: PoolManager + poke(bytes32,bytes32) that
tstores any slot) inside a B3 completion-OOG window case (G 300000, n 65536). After the failed route, poke writes
delta(A, native) = 100e12 and nonzero-delta count = 1, standing for state a broken rollback would leave behind.
Also stored: the same manager without pokes, and the unmodified manager with the poke calls (they fail).

usage: python3 -I harness/nc.py <tree/out> <tree2/out> <raw dir> <results dir> <block hex>
Writes results/nc_poke.json in the window_*.json format, for harness/judge.py.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clib  # noqa: E402
from clib import NAT, parse, run_many, twin_limited  # noqa: E402

OUTD, OUT2, RAW, RES, BLOCK = sys.argv[1:6]
clib.init(OUTD, RAW + "/nc.jsonl")
G, NB = 300_000, 65536
DSLOT_A_NATIVE = 0x8585317b6a1447ef99fd3e54520d494537d3dbd9cb5468d528339794a42a193c  # cast keccak(abi.encode(A, 0))
COUNT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b  # src/libraries/NonzeroDeltaCount.sol:9
SETUP = [("tokmint", 10**6),
         ("unlock", [("sync", 0), ("settle", 5000 * NAT), ("mint", 0, 5000 * NAT),
                     ("sync", 1), ("toksend", 4000), ("settle", 0), ("mint", 1, 4000)])]
TAIL = [("mark", 900),
        ("unlock", [("mark", 901), ("burn", 0, 10 * NAT), ("take", 0, 0, 10 * NAT), ("mark", 904)]),
        ("mark", 902), ("take", 0, 0, 1), ("mark", 903)]


def prog(bt, pokes):
    body = [("mark", 1), ("via", 0, G, ("unlock", [("burn", 0, 100 * NAT), ("take", 0, 0, 100 * NAT), ("fin", NB, bt)]))]
    return SETUP + body + [("poke", s, v) for s, v in pokes] + [("mark", 2)] + TAIL


def route(raw):
    it = parse(raw, 0)[0]
    v = [x for x in it if x["k"] == "via" and x["gas"] == G][0]
    return it, (v["ok"], v["success"], v["gasAfter"])


def main():
    # locate the window for the planted manager (its code differs, so gas may shift a little)
    bts = list(range(107_000, 109_601, 100))
    pts = {}
    for i in range(0, len(bts), 10):
        rs, ans = run_many([prog(bt, []) for bt in bts[i:i + 10]], BLOCK, pm_out=OUT2, tag="nc-scan")
        assert rs is not None, ans
        for bt, r in zip(bts[i:i + 10], rs):
            pts[bt] = route(r["raw"])[1]
    costs = sorted(set(p[2] for p in pts.values() if p[:2] == (1, 0)))
    # the completion-OOG plateau is the (1,0) cost directly below the first ok=0 / paid point
    star = min(bt for bt in bts if pts[bt][:2] != (1, 0))
    plateau = pts[max(bt for bt in bts if bt < star)][2]
    win = [bt for bt in bts if pts[bt][:2] == (1, 0) and pts[bt][2] == plateau]
    mid = win[len(win) // 2]
    pokes = [(DSLOT_A_NATIVE, 100 * NAT), (COUNT, 1)]
    stored = []
    for name, pm_out, pk in (("NC/poke-manager/pokes-after-failed-route", OUT2, pokes),
                             ("NC/poke-manager/no-pokes", OUT2, []),
                             ("NC/unmodified-manager/poke-calls-fail", None, pokes)):
        p = prog(mid, pk)
        rs, ans = run_many([p], BLOCK, pm_out=pm_out, tag=name)
        assert rs is not None, ans
        it, rt = route(rs[0]["raw"])
        tp = twin_limited(p, it)
        ts, ans = run_many([tp], BLOCK, pm_out=pm_out, tag=name + "-twin")
        assert ts is not None, ans
        stored.append({"name": name, "burnTo": mid, "inWindow": True,
                       "route": {"ok": rt[0], "success": rt[1], "gasAfter": rt[2]}, "prog": p,
                       "case": {"ok": rs[0]["ok"], "len": rs[0]["len"], "raw": [hex(x) for x in rs[0]["raw"]]},
                       "twinProg": tp, "twin": {"ok": ts[0]["ok"], "len": ts[0]["len"],
                                                "raw": [hex(x) for x in ts[0]["raw"]]}})
    out = {"series": "NC:B3:300000:65536", "block": BLOCK, "G": G, "n": NB, "upperPlateauGasAfter": None,
           "plantedManagerScan": {bt: pts[bt] for bt in bts}, "plantedPlateau": plateau, "allCosts": costs,
           "chosenBurnTo": mid, "stored": stored}
    # the unmodified manager's plateau differs from the planted one's; W is checked against each case's own scan below
    json.dump(out, open(RES + "/nc_poke.json", "w"), indent=0, default=str)
    print(json.dumps({"star": star, "plateau": plateau, "window(step100)": [win[0], win[-1]], "mid": mid,
                      "routes": [(s["name"], s["route"]) for s in stored]}))


main()
