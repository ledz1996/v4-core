"""Fetch MegaETH headers first..last, recompute each hash, check the parentHash chain up to the header tied to Ethereum, and summarise base fees.
Usage: python3 mega_chain.py <rpc> <first> <last> <expected last hash> <out.json>"""
import sys, json, statistics
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from htlib import batch, header_hash
url, first, last, want, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
rs = batch(url, [("eth_getBlockByNumber", [hex(b), False]) for b in range(first, last + 1)], chunk=40)
hs = [r["result"] for r in rs]
fees = [int(h["baseFeePerGas"], 16) for h in hs]
res = {"rpc": url, "first": first, "last": last, "count": len(hs), "hashRecomputed": sum(1 for h in hs if header_hash(h) == h["hash"]),
       "parentLinks": sum(1 for a, b in zip(hs, hs[1:]) if b["parentHash"] == a["hash"]), "lastHash": hs[-1]["hash"], "lastHashEqualsAnchor": hs[-1]["hash"] == want,
       "seconds": int(hs[-1]["timestamp"], 16) - int(hs[0]["timestamp"], 16), "baseFeeMin": min(fees), "baseFeeMedian": int(statistics.median(fees)), "baseFeeMax": max(fees),
       "gasLimit": sorted({int(h["gasLimit"], 16) for h in hs}), "extraData": sorted({h["extraData"] for h in hs}), "miner": sorted({h["miner"] for h in hs}),
       "hashOf33317694": next((h["hash"] for h in hs if int(h["number"], 16) == 33317694), None)}
for g in (58000, 94000): res[f"cost{g}Wei"] = [g * min(fees), g * max(fees)]
json.dump({"summary": res, "headers": [{k: h[k] for k in ("number", "hash", "parentHash", "baseFeePerGas", "timestamp", "stateRoot")} for h in hs]}, open(out, "w"))
print(json.dumps(res, indent=1))
