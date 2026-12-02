#!/usr/bin/env python3
"""cycle 050 / arc-callfrom-rollback-digests: locate CallFrom completion-OOG windows on Arc (read-only eth_call with
state overrides) for the cycle 049 step2 groups B3 and C2 in FULL-digest mode, then store every window case (and
each window edge +-1 gas of burnTo) with its full digest and the full digest of its twin.

usage: python3 -I harness/window.py <tree/out> <raw dir> <results dir> <series> [<block hex>]
series: B3:200000:49152  B3:300000:65536  B3:400000:81920
        C2:burn:ok  C2:burn:completionOOGsmall  C2:mint:completionOOGsmall[:G]  C2:takeB:completionOOGsmall[:G]
        NC:<burnTo>  (planted poke-tstore manager, needs tree2/out next to tree/out; B3 G300000 n65536)

Window classification (no debug_traceCall on Arc: "method not supported", raw/probe.jsonl):
  route ok=1, success=0 and the route's gasAfter on the plateau directly below the first burnTo whose completion is
  paid. Across that plateau the CallFrom frame consumed its whole gas_limit (arc-node evm.rs:1165-1174 spend_all) and
  returned nothing; on the lower plateau the child halted and CallFrom returned (false, "") normally (evm.rs:1149-1163
  max(gas_limit, metered) with completion of an empty output = 100 <= retained), so Multicall3From decodes 96 more
  bytes and gasAfter differs by a constant. The boundary between the two plateaus is the first burnTo where the
  manager's unlock returns (child succeeded).
"""
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clib  # noqa: E402
from clib import NAT, A, parse, run_many, twin_limited, chunks, RateLimited  # noqa: E402

OUTD, RAW, RES, SERIES = sys.argv[1:5]
BLOCK = sys.argv[5] if len(sys.argv) > 5 else None
clib.init(OUTD, RAW + "/window_%s.jsonl" % SERIES.replace(":", "_"))

SETUP = [("tokmint", 10**6),
         ("unlock", [("sync", 0), ("settle", 5000 * NAT), ("mint", 0, 5000 * NAT),
                     ("sync", 1), ("toksend", 4000), ("settle", 0), ("mint", 1, 4000)])]
TAIL = [("mark", 900),
        ("unlock", [("mark", 901), ("burn", 0, 10 * NAT), ("take", 0, 0, 10 * NAT), ("mark", 904)]),
        ("mark", 902), ("take", 0, 0, 1), ("mark", 903)]

INNER = {
    "burn": (("burn", 0, 100 * NAT), [("clear", 0, 100 * NAT)]),
    "mint": (("mint", 0, 50 * NAT), [("sync", 0), ("settle", 50 * NAT), ("clear", 0, 50 * NAT)]),
    "takeB": (("take", 0, 1, 5 * NAT), [("sync", 0), ("settle", 5 * NAT), ("clear", 0, 5 * NAT)]),
}


def b3_prog(g, n, bt, pokes=()):
    body = [("mark", 1), ("via", 0, g, ("unlock", [("burn", 0, 100 * NAT), ("take", 0, 0, 100 * NAT), ("fin", n, bt)]))]
    return SETUP + body + [("poke", s, v) for s, v in pokes] + [("mark", 2)] + TAIL


def c2_prog(kind, mode, g, n, bt):
    op = INNER[kind][0]
    if mode == "ok":
        iv = ("via", 0, 100_000, op)
    else:  # completionOOGsmall
        iv = ("via", 0, 100_000, ("child", [op, ("fin", 32768, 300)]))
    cb = [("mark", 10), iv, ("mark", 11)] + INNER[kind][1] + [("fin", n, bt)]
    return SETUP + [("mark", 1), ("via", 0, g, ("unlock", cb)), ("mark", 2)] + TAIL


def top_via(items, g):
    vs = [it for it in items if it["k"] == "via" and it["gas"] == g]
    return vs[0] if vs else None


class Runner:
    def __init__(self, block, per_req, pm_out=None):
        self.block, self.per_req, self.pm_out = block, per_req, pm_out
        self.requests = 0

    def run(self, progs, tag):
        out = []
        for ch in chunks(progs, self.per_req):
            rs, ans = run_many(ch, self.block, pm_out=self.pm_out, tag=tag)
            self.requests += 1
            if rs is None:
                raise SystemExit("eth_call failed (%s): %s" % (tag, json.dumps(ans)[:400]))
            assert len(rs) == len(ch)
            out += rs
            print("  %s %d/%d" % (tag, len(out), len(progs)), flush=True)
        return out


def classify(rs, g):
    pts = []
    for r in rs:
        items, _ = parse(r["raw"], 0) if r["raw"] is not None else (None, 0)
        v = top_via(items, g) if items else None
        pts.append(None if v is None else (v["ok"], v["success"], v["gasAfter"]))
    return pts


CACHE = {}  # bt -> (ok, success, gasAfter) of the route under test; persisted in results/pts_<series>.json


def sweep(runner, mk, bts, g, tag):
    todo = [bt for bt in bts if bt not in CACHE]
    if todo:
        rs = runner.run([mk(bt) for bt in todo], tag)
        for bt, p in zip(todo, classify(rs, g)):
            CACHE[bt] = None if p is None else tuple(p)
    return {bt: (CACHE[bt], None) for bt in bts}


def first_paid_after_failrun(pts):
    """smallest bt in the top-most ok=1/success=0 run's upper neighbour: first bt above a (1,0) point that is not (1,0)"""
    bts = sorted(pts)
    star = None
    for a, b in zip(bts, bts[1:]):
        pa, pb = pts[a][0], pts[b][0]
        if pa and pa[:2] == (1, 0) and not (pb and pb[:2] == (1, 0)):
            star = b
    return star


def main():
    if BLOCK:
        block = BLOCK
    else:
        block = clib.rpc("eth_getBlockByNumber", ["latest", False])["result"]["number"]
    kind = SERIES.split(":")[0]
    rec = {"series": SERIES, "block": block, "rpc": "https://rpc.mainnet.arc.io"}
    pm_out = None
    if kind == "B3":
        g, n = int(SERIES.split(":")[1]), int(SERIES.split(":")[2])
        mk = lambda bt: b3_prog(g, n, bt)  # noqa: E731
        coarse = list(range(5000, g - 40_000 + 1, 1000))
    elif kind == "C2":
        parts = SERIES.split(":")
        k, mode = parts[1], parts[2]
        # step2.py used G 420000; in full-digest mode the mint/takeB outer child cannot complete under 420000 at any
        # burnTo (results/log + raw/diag_c2b.jsonl), so those series take G from a 4th field
        g, n = (int(parts[3]) if len(parts) > 3 else 420_000), 81920
        mk = lambda bt: c2_prog(k, mode, g, n, bt)  # noqa: E731
        coarse = list(range(100_000, 230_000 + 1, 1000))
    else:
        raise SystemExit("series")
    per = max(1, min(10, 26_000_000 // (g + 700_000)))
    R = Runner(block, per, pm_out)
    rec["G"], rec["n"], rec["completionGasFormula"] = g, n, 100 + 3 * (-(-(n + 64) // 32))
    cfn = RES + "/pts_%s_%s.json" % (SERIES.replace(":", "_"), block)
    if os.path.exists(cfn):
        CACHE.update({int(k): (None if v is None else tuple(v)) for k, v in json.load(open(cfn)).items()})
    try:
        pts = sweep(R, mk, coarse, g, "coarse")
        star = first_paid_after_failrun(pts)
        rec["coarse"] = {bt: pts[bt][0] for bt in sorted(pts)}
        if star is None:
            raise SystemExit("no ok=1/success=0 -> paid transition in the coarse sweep")
        fine_bts = list(range(star - 8000, star + 401, 25))
        fpts = sweep(R, mk, fine_bts, g, "fine")
        rec["fine"] = {bt: fpts[bt][0] for bt in sorted(fpts)}
        star2 = first_paid_after_failrun(fpts)
        # the plateau directly below star2
        below = [bt for bt in sorted(fpts) if bt < star2]
        top = fpts[below[-1]][0]
        assert top[:2] == (1, 0), top
        plateau = top[2]
        lo_fine = below[-1]
        for bt in reversed(below):
            if fpts[bt][0] == top:
                lo_fine = bt
            else:
                break
        rec["upperPlateauGasAfter"] = plateau
        rec["lowerNeighbour"] = fpts[lo_fine - 25][0] if (lo_fine - 25) in fpts else None
        # 1-gas sweeps around both edges
        e_lo = sweep(R, mk, list(range(lo_fine - 40, lo_fine + 1)), g, "edge-lo")
        e_hi = sweep(R, mk, list(range(star2 - 40, star2 + 1)), g, "edge-hi")
        bt_lo = min(bt for bt in e_lo if e_lo[bt][0] == top and all(e_lo[x][0] == top for x in e_lo if x >= bt))
        bt_hi = max(bt for bt in e_hi if e_hi[bt][0] == top and all(e_hi[x][0] == top for x in e_hi if x <= bt))
        rec["window"] = {"burnToLow": bt_lo, "burnToHigh": bt_hi,
                         "belowLow": e_lo[bt_lo - 1][0], "aboveHigh": e_hi[bt_hi + 1][0]}
        allpts = {}
        for d in (pts, fpts, e_lo, e_hi):
            allpts.update(d)
        sel = sorted(set([bt for bt in allpts if bt_lo <= bt <= bt_hi] +
                         [bt_lo - 1, bt_lo, bt_lo + 1, bt_hi - 1, bt_hi, bt_hi + 1]))
        # run the selected cases again in one fresh pass (so case and twin come from the same block and code), then twins
        cases = R.run([mk(bt) for bt in sel], "selected")
        items = [parse(c["raw"], 0)[0] for c in cases]
        tprogs = [twin_limited(mk(bt), it) for bt, it in zip(sel, items)]
        twins = R.run(tprogs, "twin")
        stored = []
        for bt, c, it, tp, t in zip(sel, cases, items, tprogs, twins):
            v = top_via(it, g)
            stored.append({"name": "%s/G%d/n%d/burnTo%d" % (SERIES, g, n, bt), "burnTo": bt,
                           "inWindow": bt_lo <= bt <= bt_hi,
                           "route": {"ok": v["ok"], "success": v["success"], "gasAfter": v["gasAfter"]},
                           "prog": mk(bt), "case": {"ok": c["ok"], "len": c["len"], "raw": [hex(x) for x in c["raw"]]},
                           "twinProg": tp, "twin": {"ok": t["ok"], "len": t["len"],
                                                    "raw": None if t["raw"] is None else [hex(x) for x in t["raw"]]}})
        rec["stored"] = stored
    except RateLimited as e:
        rec["stoppedRule12"] = str(e)
        print("RATE LIMITED, stopping:", e)
    except Exception as e:  # keep what was measured
        rec["error"] = repr(e)
        print("ERROR", repr(e))
    finally:
        json.dump({str(k): v for k, v in sorted(CACHE.items())}, open(cfn, "w"))
    rec["requests"] = R.requests
    fn = RES + "/window_%s.json" % SERIES.replace(":", "_")
    json.dump(rec, open(fn, "w"), indent=0, default=str)
    w = rec.get("window")
    print(json.dumps({"series": SERIES, "window": w, "stored": len(rec.get("stored", [])),
                      "requests": R.requests, "plateau": rec.get("upperPlateauGasAfter")}))


if __name__ == "__main__":
    main()
