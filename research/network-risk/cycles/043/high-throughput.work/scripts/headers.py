"""Fetch N consecutive headers ending at the finalized block, recompute each hash, check the parentHash chain, and report base fees.
Usage: python3 headers.py <rpc> <count> <out.json> [second rpc for the tip hash]"""
import sys, json, statistics
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from htlib import rpc, batch, header_hash
url, n, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
tip = rpc(url, "eth_getBlockByNumber", ["finalized", False])["result"]
top = int(tip["number"], 16)
rs = batch(url, [("eth_getBlockByNumber", [hex(b), False]) for b in range(top - n + 1, top + 1)], chunk=32)
hs = [r["result"] for r in rs]
ok_hash = sum(1 for h in hs if header_hash(h) == h["hash"])
ok_chain = sum(1 for a, b in zip(hs, hs[1:]) if b["parentHash"] == a["hash"])
fees = [int(h["baseFeePerGas"], 16) for h in hs]
res = {"rpc": url, "first": top - n + 1, "last": top, "lastHash": hs[-1]["hash"], "lastStateRoot": hs[-1]["stateRoot"], "lastTimestamp": int(hs[-1]["timestamp"], 16),
       "seconds": int(hs[-1]["timestamp"], 16) - int(hs[0]["timestamp"], 16),
       "hashRecomputed": ok_hash, "of": len(hs), "parentLinks": ok_chain, "ofLinks": len(hs) - 1,
       "baseFeeMin": min(fees), "baseFeeMedian": int(statistics.median(fees)), "baseFeeMax": max(fees), "baseFeeLast": fees[-1],
       "keys": sorted(hs[-1].keys())}
for g in (58000, 94000):
    res[f"cost{g}Wei"] = [g * min(fees), g * int(statistics.median(fees)), g * max(fees)]
if len(sys.argv) > 4:
    res["otherEndpoints"] = {}
    for u in sys.argv[4:]:
        r = rpc(u, "eth_getBlockByNumber", [hex(top), False]).get("result") or {}
        res["otherEndpoints"][u] = r.get("hash")
json.dump({"summary": res, "headers": hs}, open(out, "w"))
print(json.dumps(res, indent=1))
