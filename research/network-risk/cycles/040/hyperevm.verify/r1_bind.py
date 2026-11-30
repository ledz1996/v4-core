"""R1 binding: the PoolManager logs the replicas served (out/pm_logs.json) against the receipts whose root was recomputed.
For each block: hash recomputed by gotrie == blockHash on the replica logs; the PoolManager logs inside the receipts equal the replica logs, in order."""
import json, sys
from vrpc import PM
res = {json.loads(l)["tag"].split(":")[1]: json.loads(l) for l in open("out/r1_result_hypurr.jsonl")}
rep = {}
for l in json.load(open("out/pm_logs.json"))["logs"]:
    rep.setdefault(int(l["blockNumber"], 16), []).append(l)
bad = 0; nlogs = 0; nblocks = 0; types = {}; status = {}; sysn = 0
for fn in ("out/r1_hypurr.jsonl", "out/r1_official_fill.jsonl"):
    for line in open(fn):
        d = json.loads(line); b = int(d["tag"].split(":")[1]); r = res[str(b)]; nblocks += 1
        mine = [(l["address"].lower(), tuple(l["topics"]), l["data"]) for rc in d["receipts"] for l in rc["logs"] if l["address"].lower() == PM]
        theirs = [(l["address"].lower(), tuple(l["topics"]), l["data"]) for l in rep[b]]
        ok = r["rootEqual"] and r["hashEqual"] and mine == theirs and all(l["blockHash"] == r["hash"] for l in rep[b])
        # log index and tx index as the replica reports them against the position in the header-bound receipts
        flat = [(i, l) for i, rc in enumerate(d["receipts"]) for l in rc["logs"]]
        idx = {}
        for k, (i, l) in enumerate(flat):
            if l["address"].lower() == PM: idx[len(idx)] = (i, k)
        for n, l in enumerate(rep[b]):
            if (int(l["transactionIndex"], 16), int(l["logIndex"], 16)) != idx[n]: types["indexShift"] = types.get("indexShift", 0) + 1
        for rc in d["receipts"]:
            status[rc["status"]] = status.get(rc["status"], 0) + 1
        nlogs += len(mine); bad += (not ok)
print(json.dumps({"blocks": nblocks, "pmLogsInBoundReceipts": nlogs, "blocksNotBound": bad, "replicaIndexDiffers": types, "receiptStatus": status}))
