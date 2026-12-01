"""Is the generated call tree the mined execution? For every PoolManager transaction of every closed transition the whole
transaction is rerun from parent block state (as arcbuild.py did) and (1) every log of the rerun, contract logs and
native Transfer logs of the system emitter alike, is compared in order with the receipt whose root arcverify recomputed,
(2) the rerun's call tree is compared with the tree stored in the transition file.
usage: arcwitlogs.py <dir> [...] <out.jsonl>"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import arcbuild as B
import lazyreplay24 as L
L.W = B.make_recorder(L); L.MAX_STEPS = 60_000_000
done = set()
if os.path.exists(sys.argv[-1]):
    for l in open(sys.argv[-1]): done.add(json.loads(l)["tx"])
out = open(sys.argv[-1], "a"); n = eq = 0
for d in sys.argv[1:-1]:
    for l in open(os.path.join(d, "verdicts.jsonl")):
        r = json.loads(l)
        if not r.get("ok"): continue
        cap = json.load(open(os.path.join(d, r["file"])))
        for b in cap["blocks"]:
            blk = b["block"]; rc = b["receipts"]; cand = sorted(int(k) for k in b["calls"])
            for k in cand:
                h = blk["transactions"][k]["hash"]
                if h in done: continue
                txs = [(blk["transactions"][j], rc[j]) for j in cand if j <= k]
                try:
                    base, w, ok, ret, err, rounds, nts = L.replay_prefix(B.OFFICIAL, txs, blk)
                    theirs = [(x["address"].lower(), [t.lower() for t in x["topics"]], x["data"].lower()) for x in rc[k]["logs"]]
                    mine = [("0x%040x" % ad, ["0x%064x" % t for t in tp], "0x" + bytes(dd).hex()) for (ad, tp, dd) in w.logs]
                    row = {"file": r["file"], "tx": h, "logsReceipt": len(theirs), "logsRerun": len(mine), "logsEqual": mine == theirs, "treeEqualsStored": w.root == b["calls"][str(k)], "status": rc[k]["status"]}
                except Exception as e:
                    row = {"file": r["file"], "tx": h, "error": f"{type(e).__name__}: {e}"[:200]}
                n += 1; eq += bool(row.get("logsEqual")); out.write(json.dumps(row) + "\n"); out.flush()
print(json.dumps({"transactions": n, "allLogsEqualReceipt": eq}))
