#!/usr/bin/env python3
"""Measures, on Arc, the smallest gas the wrapper child must leave (burnTo) for a CallFrom route to report
success, as a function of the returned byte count n and the gas G given to Multicall3From.tryAggregate.
usage: python3 -I harness/gasmodel.py <harness> <tree/out> <raw> <results>"""
import json, sys
sys.path.insert(0, sys.argv[1])
import lib
from lib import *
lib.init(sys.argv[2], sys.argv[3] + "/gasmodel.jsonl")
RES = sys.argv[4]
SETUP = [("tokmint", 10**6),
         ("unlock", [("sync", 0), ("settle", 5000 * NAT), ("mint", 0, 5000 * NAT)])]
blk = rpc("eth_getBlockByNumber", ["latest", False])["result"]["number"]
def prog(G, n, bt, entry=0, kid=None):
    kid = kid or [("xfer", 0, 7 * NAT)]
    return [("compact",)] + SETUP + [("mark", 1), ("via", entry, G, ("child", kid + [("fin", n, bt)])), ("mark", 2)]
def outcome(c):
    v = flat(c["items"], "via")[0]
    m = flat_marks(c["items"])
    return v["ok"], v["success"], m[0][1] != m[1][1]
out = {"block": blk, "rows": []}
for G in (120_000, 200_000, 320_000, 1_000_000):
    for n in (4096, 16384, 32768, 65536, 131072):
        if n == 65536 and G == 200_000:
            pass
        bts = list(range(100, 8001, 100)) + list(range(8500, 40001, 500))
        per = max(1, 26_000_000 // (G + 450_000))
        cs = []
        for ch in chunks(bts, per):
            c1, ans = run_many([prog(G, n, bt) for bt in ch], blk, tag="gasmodel")
            if c1 is None:
                print(G, n, ans); cs = None; break
            cs += c1
        if cs is None:
            continue
        res = [(bt,) + outcome(c) for bt, c in zip(bts, cs)]
        first = min([bt for bt, ok, su, ch in res if su == 1], default=None)
        # refine at step 5 in the 100-wide bracket
        if first is not None and first > 100:
            bts2 = list(range(first - 100, first + 1, 5))
            cs2 = []
            for ch in chunks(bts2, per):
                cs2 += run_many([prog(G, n, bt) for bt in ch], blk, tag="gasmodel-fine")[0]
            res2 = [(bt,) + outcome(c) for bt, c in zip(bts2, cs2)]
            first = min([bt for bt, ok, su, ch in res2 if su == 1], default=first)
            res += res2
        incons = [r for r in res if (r[2] == 1) != r[3]]
        mono = all((su == 1) == (bt >= first) for bt, ok, su, ch in res) if first is not None else None
        completion = 100 + 3 * (-(-max(n, 0) // 32))
        runs = []
        for bt, ok, su, ch in sorted(set(res)):
            key = "ok=%d success=%d changed=%d" % (ok, su, ch)
            if runs and runs[-1][0] == key:
                runs[-1][2] = bt
            else:
                runs.append([key, bt, bt])
        row = {"G": G, "n": n, "runs": runs, "firstBurnToWithSuccess": first, "monotone": mono, "completionGasForN": completion,
               "successWithoutStateChange_or_failureWithStateChange": len(incons), "points": len(res)}
        out["rows"].append(row)
        print(row, flush=True)
json.dump(out, open(RES + "/gasmodel.json", "w"), indent=1)
