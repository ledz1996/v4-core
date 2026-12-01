"""Fetch one finalized header from several public endpoints, recompute its hash, and save it."""
import json, sys, urllib.request, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ethlib import header_hash

EPS = ["https://ethereum-rpc.publicnode.com", "https://eth.drpc.org", "https://rpc.flashbots.net"]
def rpc(url, method, params):
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 {"content-type": "application/json", "user-agent": "curl/8"})
    return json.load(urllib.request.urlopen(req, timeout=40))

out = sys.argv[1]
fin = rpc(EPS[0], "eth_getBlockByNumber", ["finalized", False])["result"]
num = fin["number"]
res = {"number": int(num, 16), "endpoints": {}}
for u in EPS:
    try:
        b = rpc(u, "eth_getBlockByNumber", [num, False])["result"]
        hh = "0x" + header_hash(b).hex()
        res["endpoints"][u] = {"hash": b["hash"], "recomputed": hh, "match": hh == b["hash"], "stateRoot": b["stateRoot"],
                               "baseFeePerGas": int(b["baseFeePerGas"], 16), "timestamp": int(b["timestamp"], 16),
                               "extraData": b["extraData"]}
        if u == EPS[0]:
            res["header"] = {k: v for k, v in b.items() if k not in ("transactions", "uncles", "withdrawals")}
            res["withdrawals"] = b.get("withdrawals")
    except Exception as e:
        res["endpoints"][u] = {"error": str(e)[:200]}
json.dump(res, open(out, "w"), indent=1)
for u, v in res["endpoints"].items(): print(u, v)
