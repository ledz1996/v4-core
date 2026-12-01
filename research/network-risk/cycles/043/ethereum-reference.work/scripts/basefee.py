"""Fetch the 64 headers that end at the finalized block, check each hashes to the next one's parentHash
(so every base fee is bound to the finalized hash), and price 58,000 and 94,000 gas."""
import json, sys, urllib.request, os, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ethlib import header_hash
hdr = json.load(open(sys.argv[1])); n = hdr["number"]; K = 64
def batch(url, nums):
    body = [{"jsonrpc": "2.0", "id": i, "method": "eth_getBlockByNumber", "params": [hex(x), False]} for i, x in enumerate(nums)]
    req = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json", "user-agent": "curl/8"})
    r = json.load(urllib.request.urlopen(req, timeout=60))
    return [x["result"] for x in sorted(r, key=lambda x: x["id"])]
blocks = []
for lo in range(n - K + 1, n + 1, 16):
    blocks += batch(sys.argv[3], list(range(lo, lo + 16)))
want = hdr["header"]["hash"]; ok = True
for b in reversed(blocks):
    h = "0x" + header_hash(b).hex()
    ok = ok and h == want
    want = b["parentHash"]
fees = [int(b["baseFeePerGas"], 16) for b in blocks]
def cost(f): return {"58000": 58000 * f, "94000": 94000 * f}
res = {"from": n - K + 1, "to": n, "chainedToFinalizedHash": ok, "min": min(fees), "median": int(statistics.median(fees)), "max": max(fees),
       "atFinalized": fees[-1], "costWei": {"atFinalized": cost(fees[-1]), "min": cost(min(fees)), "median": cost(int(statistics.median(fees))), "max": cost(max(fees))},
       "gasLimit": int(blocks[-1]["gasLimit"], 16), "baseFees": fees}
fh = json.load(open(sys.argv[4]))["result"]; bf = [int(x, 16) for x in fh["baseFeePerGas"]]
res["feeHistory1024"] = {"oldest": int(fh["oldestBlock"], 16), "count": len(bf), "min": min(bf), "median": int(statistics.median(bf)), "max": max(bf),
                         "costWei": {"min": cost(min(bf)), "median": cost(int(statistics.median(bf))), "max": cost(max(bf))}, "grade": "D, RPC answer only"}
json.dump(res, open(sys.argv[2], "w"), indent=1)
print({k: v for k, v in res.items() if k != "baseFees"})
