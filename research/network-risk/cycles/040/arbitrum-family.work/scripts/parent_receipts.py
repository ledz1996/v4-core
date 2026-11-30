"""Tie the AssertionCreated and AssertionConfirmed logs to the parent chain block that holds them: recompute the block
hash from the header RLP, compare the header with a second provider, rebuild the receipts trie from eth_getBlockReceipts
and compare its root with the header, and find the log inside. Writes raw/parent-receipts-<chain>.json."""
import sys, copy; from lib import *; from mpt import receipts_root
from rollup_state import R
def one(c, n, want_log, label):
    PP = [c["parent"], c["second"]] + c.get("more", [])
    h, u1 = rpc_any(PP, "eth_getBlockByNumber", [hex(n), False]); row = {"what": label, "block": n, "hash": h["hash"], "hashRecomputed": header_hash(h), "headerFrom": u1}
    others = []
    for u in PP:
        if u == u1: continue
        try:
            h2 = rpc(u, "eth_getBlockByNumber", [hex(n), False], tries=1); others.append({"rpc": u, "sameHash": h2["hash"] == h["hash"], "sameReceiptsRoot": h2["receiptsRoot"] == h["receiptsRoot"]})
        except Exception as e: others.append({"rpc": u, "error": str(e)[:80]})
    row["otherProviders"] = others
    rc, u2 = rpc_any(PP, "eth_getBlockReceipts", [hex(n)]); row["receiptsFrom"] = u2; row["receipts"] = len(rc)
    root = receipts_root(rc); row["receiptsRootHeader"] = h["receiptsRoot"]; row["receiptsRootRecomputed"] = root; row["receiptsRootOK"] = root == h["receiptsRoot"]
    if not row["receiptsRootOK"]:
        # HyperEVM blocks also hold system transactions; try the subsets a node may hash
        nonsys = [r for r in rc if int(r.get("gasUsed", "0x0"), 16) != 0 or r.get("from", "").lower() != "0x2222222222222222222222222222222222222222"]
        row["altTried"] = {"withoutZeroGasSystem": receipts_root(nonsys) == h["receiptsRoot"], "count": len(nonsys)}
    hit = [(i, j) for i, r in enumerate(rc) for j, l in enumerate(r["logs"]) if l["topics"] == want_log["topics"] and l["data"] == want_log["data"] and l["address"].lower() == want_log["address"].lower()]
    row["logInReceipts"] = hit
    if hit and row["receiptsRootOK"]:
        r2 = copy.deepcopy(rc); d = r2[hit[0][0]]["logs"][hit[0][1]]["data"]; r2[hit[0][0]]["logs"][hit[0][1]]["data"] = d[:10] + ("0" if d[10] != "0" else "1") + d[11:]
        row["plantedLogFaultCaught"] = receipts_root(r2) != h["receiptsRoot"]
    json.dump({"header": h, "receipts": rc}, open(os.path.join(RAW, f"parent-receipts-{label}.json"), "w"))
    return row
for cid in sys.argv[1:]:
    c = R[cid]; a = json.load(open(os.path.join(RAW, f"assertion-{cid}.json")))
    out = {"chainId": cid, "rows": [one(c, int(a["createdLog"]["blockNumber"], 16), a["createdLog"], f"{cid}-created"),
                                    one(c, int(a["confirmedLog"]["blockNumber"], 16), a["confirmedLog"], f"{cid}-confirmed")]}
    save(f"parent-receipts-{cid}.json", out)
    for r in out["rows"]: print(cid, {k: v for k, v in r.items() if k not in ("otherProviders",)}, [(o.get("rpc", "")[8:30], o.get("sameHash")) for o in r["otherProviders"]])
