"""Recorded obligations (sum of transfers in less transfers out, in the units of each transfer) against the balance held, at chosen transactions.
usage: python3 -I ampl_share.py <raw dir> <tx hash prefix,...>"""
import sys, json
raw = sys.argv[1]; want = sys.argv[2].split(",")
d = json.load(open(raw + "/ampl_xamp_logs.json"))["tenderly"]
ev = [("in", l) for l in d["ampl_in"]] + [("out", l) for l in d["ampl_out"]] + [("rebase", l) for l in d["ampl_rebase"]]
ev.sort(key=lambda x: (int(x[1]["blockNumber"], 16), int(x[1]["logIndex"], 16)))
TOTAL_GONS = (2**256 - 1) - ((2**256 - 1) % (50 * 10**6 * 10**9))
supply = None; gons = 0; sin = 0; sout = 0; falls = 0; rises = 0; res = []; seen = set()
for k, l in ev:
    if k == "rebase":
        s = int(l["data"], 16)
        if supply is not None and gons:
            ch = gons // (TOTAL_GONS // s) - gons // (TOTAL_GONS // supply)
            if ch < 0: falls -= ch
            else: rises += ch
        supply = s; continue
    v = int(l["data"], 16); tx = l["transactionHash"]
    hit = [w for w in want if tx.startswith(w)]
    if hit and tx not in seen:
        seen.add(tx); B = gons // (TOTAL_GONS // supply); O = sin - sout
        res.append({"tx": tx, "block": int(l["blockNumber"], 16), "balanceBefore": B, "recordedBefore": O, "shortBefore": O - B, "fallsSoFar": falls, "risesSoFar": rises, "supply": supply})
    g = v * (TOTAL_GONS // supply)
    if k == "in": gons += g; sin += v
    else: gons -= g; sout += v
print(json.dumps(res, indent=1))
print("total transferred in", sin, "out", sout, "in less out", sin - sout, "falls", falls, "rises", rises, "balance", gons // (TOTAL_GONS // supply), "check", sin - sout - falls + rises)
json.dump({"points": res, "totalIn": sin, "totalOut": sout, "falls": falls, "rises": rises, "balance": gons // (TOTAL_GONS // supply)}, open(raw + "/ampl_share.json", "w"), indent=1)
