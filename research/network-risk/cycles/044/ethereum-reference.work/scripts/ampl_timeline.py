"""AMPL at the PoolManager from logs: running balance in gons-equivalent, with every rebase applied as supply ratio.
usage: python3 -I ampl_timeline.py <raw dir>"""
import sys, json
from fractions import Fraction
raw = sys.argv[1]
d = json.load(open(raw + "/ampl_xamp_logs.json")); r = d["tenderly"]
ev = [("in", l) for l in r["ampl_in"]] + [("out", l) for l in r["ampl_out"]] + [("rebase", l) for l in r["ampl_rebase"]]
ev.sort(key=lambda x: (int(x[1]["blockNumber"], 16), int(x[1]["logIndex"], 16)))
TOTAL_GONS = (2**256 - 1) - ((2**256 - 1) % (50 * 10**6 * 10**9))
supply = None; gons = 0; rows = []; falls = []; rises = []
# supply before the first rebase in range is unknown from logs alone; first rebase in range has change 0 only if equal, so read lazily
for k, l in ev:
    b = int(l["blockNumber"], 16)
    if k == "rebase":
        s = int(l["data"], 16)
        if supply is not None and s != supply and gons:
            before = gons // (TOTAL_GONS // supply); after = gons // (TOTAL_GONS // s)
            rec = {"block": b, "tx": l["transactionHash"], "epoch": int(l["topics"][1], 16), "supplyBefore": supply, "supplyAfter": s, "balanceBefore": before, "balanceAfter": after, "change": after - before}
            (falls if after < before else rises).append(rec)
        supply = s
    else:
        assert supply is not None
        v = int(l["data"], 16); g = v * (TOTAL_GONS // supply); gons += g if k == "in" else -g
        rows.append((b, k, v, gons // (TOTAL_GONS // supply)))
print("transfers in", len(r["ampl_in"]), "out", len(r["ampl_out"]), "rebases", len(r["ampl_rebase"]))
print("final balance by logs", gons // (TOTAL_GONS // supply), "gons", gons, "supply", supply)
print("falls with no transfer while balance nonzero", len(falls), "sum", sum(f["change"] for f in falls))
print("rises with no transfer while balance nonzero", len(rises), "sum", sum(f["change"] for f in rises))
big = sorted(falls, key=lambda f: f["change"])[:12]
for f in big: print(f)
print("peak balance", max(rows, key=lambda x: x[3]))
print("first", rows[0], "last", rows[-1])
json.dump({"falls": falls, "rises": rises, "finalByLogs": gons // (TOTAL_GONS // supply), "transfers": rows}, open(raw + "/ampl_timeline.json", "w"), indent=1)
