#!/usr/bin/env python3
"""cycle 051 / arc-callfrom-transient-rollback: locate one series' regions over burnTo and store full-digest cases
plus twins (read-only eth_call with state overrides on Arc, chainId 5042).

usage: python3 -I harness/series.py <tree/out> <raw> <results> <shape> <entry> <G> <n> <block>
shape S1 or B3; entry 0 tryAggregate(false), 1 aggregate3(allowFailure), 2 Memo.memo

Regions of the route under test as burnTo grows (no debug_traceCall on Arc, so by route record and cost plateau):
  H  child halted: PM.unlock runs out of gas after the callback; CallFrom returns (false,"") normally
     (evm.rs:1149-1163). entries 0/1: ok=1 success=0 cost c_H; entry 2: Memo reverts with Error(string), len 68.
  W  completion OOG: the child succeeded, record_regular_cost fails, spend_all + revert_subcall_checkpoint
     (evm.rs:1165-1176, 1228-1237); CallFrom returns nothing. A distinct constant cost below c_H.
  P  ok=0 and cost > G: the parent (Multicall3From / Memo) ran out of gas after a paid completion; the whole parent
     frame reverts, the checkpoint taken and committed at once (evm.rs:1039-1040) has no effect of its own.
  S  ok=1 success=1: completion paid, route kept.
Stored: every 25-gas step of W plus +-1 at both W edges (located by 1-gas sweeps), >= 55 evenly spaced P cases
(lowest and highest P bt included), and 6 S cases (non-vacuity).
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

OUTD, RAW, RES, SH, E, G, N, BLOCK = sys.argv[1:9]
E, G, N = int(E), int(G), int(N)
TAG = "%s_e%d_%d_%d" % (SH, E, G, N)
clib.init(OUTD, RAW + "/series_%s.jsonl" % TAG)


def is_P(p):
    # whole parent frame out of gas: ok=0, no revert data, cost above the cap (Memo's halted-child revert carries
    # Error(string), len 68, and can cost more than G at G 200000, so len == 0 is required)
    return p is not None and p[0] == 0 and p[3] == 0 and p[2] > G


def is_S(p):
    return p is not None and p[0] == 1 and p[1] == 1


def main():
    R = Runner(BLOCK, max(1, min(10, 26_000_000 // (G + 900_000))))
    C = PointCache(RES + "/pts_%s_%s.json" % (TAG, BLOCK))
    mk = lambda bt: prog(SH, E, G, N, bt)  # noqa: E731
    gf = lambda x: G  # noqa: E731
    rec = {"series": TAG, "shape": SH, "entry": E, "G": G, "n": N, "block": BLOCK, "rpc": "https://rpc.mainnet.arc.io", "tok": addrs.TOK, "R": TOKEN_UNITS_R, "a": A_AMT,
           "completionGas": 100 + 3 * (-(-(N + 64) // 32))}
    try:
        coarse = C.sweep(R, mk, list(range(5000, G - 40_000 + 1, 1000)), E, gf, "coarse")
        bts = sorted(coarse)
        H = coarse[bts[0]]
        starP = min(bt for bt in bts if is_P(coarse[bt]))
        sLo = min(bt for bt in bts if bt > starP and is_S(coarse[bt]))
        fine = C.sweep(R, mk, list(range(starP - 8000, starP + 1, 25)), E, gf, "fine")
        fb = sorted(fine)
        star2 = min(bt for bt in fb if is_P(fine[bt]))
        below = [bt for bt in fb if bt < star2]
        Wsig = fine[below[-1]]
        assert Wsig != H and Wsig[1] == 0 and Wsig[3] == 0 and not is_P(Wsig), (Wsig, H)
        run = [bt for bt in below if fine[bt] == Wsig]
        lo_f = below[-1]
        for bt in reversed(below):
            if fine[bt] != Wsig:
                break
            lo_f = bt
        e_lo = C.sweep(R, mk, list(range(lo_f - 40, lo_f + 1)), E, gf, "edge-lo")
        e_hi = C.sweep(R, mk, list(range(star2 - 40, star2 + 1)), E, gf, "edge-hi")
        bt_lo = min(bt for bt in e_lo if all(e_lo[x] == Wsig for x in e_lo if x >= bt))
        bt_hi = max(bt for bt in e_hi if all(e_hi[x] == Wsig for x in e_hi if x <= bt))
        # top edge of P: 25-gas then 1-gas sweep below the first S point
        pt = C.sweep(R, mk, list(range(sLo - 1000, sLo + 1, 25)), E, gf, "ptop")
        p25 = max(bt for bt in pt if is_P(pt[bt]))
        pt1 = C.sweep(R, mk, list(range(p25, p25 + 26)), E, gf, "ptop1")
        pHi = max(bt for bt in pt1 if is_P(pt1[bt]) and all(is_P(pt1[x]) for x in pt1 if x <= bt))
        pLo = bt_hi + 1
        rec.update({"H": H, "Wsig": Wsig, "window": {"burnToLow": bt_lo, "burnToHigh": bt_hi, "width": bt_hi - bt_lo + 1,
                    "belowLow": C.d.get(bt_lo - 1), "aboveHigh": C.d.get(bt_hi + 1)},
                    "P": {"low": pLo, "high": pHi, "aboveHigh": C.d.get(pHi + 1)}, "coarse": {b: coarse[b] for b in bts},
                    "fineRun": [run[0], run[-1]] if run else None})
        sel = []
        for bt in sorted(set([b for b in fb if bt_lo <= b <= bt_hi] + [bt_lo - 1, bt_lo, bt_lo + 1, bt_hi - 1, bt_hi,
                                                                       bt_hi + 1])):
            sel.append((bt, "window" if bt_lo <= bt <= bt_hi else "windowEdgeOutside"))
        k = 55
        pset = sorted(set([pLo + (pHi - pLo) * i // (k - 1) for i in range(k)]))
        sel += [(bt, "parentOOG") for bt in pset if bt != pLo]  # pLo == bt_hi + 1 is already stored as an edge
        sset = [pHi + 1, pHi + 2, sLo, sLo + 1000, sLo + 5000, sLo + 20000]
        sel += [(bt, "success") for bt in sset if bt <= G - 20_000]
        cases = R.run([mk(bt) for bt, _ in sel], "selected")
        items = [parse(c["raw"], 0)[0] for c in cases]
        tprogs = [twin_limited(mk(bt), it) for (bt, _), it in zip(sel, items)]
        twins = R.run(tprogs, "twin")
        stored = []
        for (bt, region), c, it, tp, t in zip(sel, cases, items, tprogs, twins):
            v = top_via(it, E, G)
            stored.append({"name": "%s/burnTo%d" % (TAG, bt), "burnTo": bt, "region": region,
                           "inWindow": region == "window",
                           "route": None if v is None else [v["ok"], v["success"], v["gasAfter"], v["len"]],
                           "prog": mk(bt), "case": {"ok": c["ok"], "len": c["len"],
                                                    "raw": None if c["raw"] is None else [hex(x) for x in c["raw"]]},
                           "twinProg": tp, "twin": {"ok": t["ok"], "len": t["len"],
                                                    "raw": None if t["raw"] is None else [hex(x) for x in t["raw"]]}})
        rec["stored"] = stored
    except clib.RateLimited as e:
        rec["stoppedRule12"] = str(e)
        print("RATE LIMITED, stopping:", e)
    except Exception as e:
        rec["error"] = repr(e)
        print("ERROR", repr(e))
        raise
    finally:
        C.save()
        rec["requests"] = R.requests
        json.dump(rec, open(RES + "/series_%s.json" % TAG, "w"), indent=0, default=str)
    print(json.dumps({"series": TAG, "H": rec.get("H"), "Wsig": rec.get("Wsig"), "window": rec.get("window"),
                      "P": rec.get("P"), "stored": len(rec.get("stored", [])), "requests": R.requests}))


if __name__ == "__main__":
    main()
