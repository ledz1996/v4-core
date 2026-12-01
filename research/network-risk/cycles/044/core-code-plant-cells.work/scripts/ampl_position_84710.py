"""History of the largest remaining AMPL position (PositionManager token 84710, pool 0x392e75...), its owner, and the
rebase falls of the PoolManager's AMPL balance by period. Read-only.
Usage: python3 -I ampl_position_84710.py <scriptsdir> <history.json> <out.json>"""
import sys, json
sys.path.insert(0, sys.argv[1])
from rpc import call
URL = "https://gateway.tenderly.co/public/mainnet"
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"; POSM = "0xbd216513d74c8cf14cf4747e6aaa6420ff64ee9e"
ML = "0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec"
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
PID = "0x392e75beb7db52ba0c29215d96b3de73a956eab004244a1f1726113a75df20ca"
def s256(h):
    v = int(h, 16); return v - (1 << 256) if v >> 255 else v
def rpc(m, p):
    r = call(URL, m, p, 120)
    if "result" not in r: raise RuntimeError(json.dumps(r)[:300])
    return r["result"]
hist = json.load(open(sys.argv[2]))
logs = rpc("eth_getLogs", [{"address": PM, "topics": [ML, PID], "fromBlock": hex(21800000), "toBlock": "latest"}])
out = {"tokenId": 84710, "events": [], "allPositionsOfPool": {}}
allpos = {}
for l in logs:
    d = l["data"][2:]; salt = int(d[192:256], 16); lo, hi, dl = s256(d[0:64]), s256(d[64:128]), s256(d[128:192])
    k = "%d:%d:%d" % (salt, lo, hi)
    allpos.setdefault(k, []).append([int(l["blockNumber"], 16), dl, l["transactionHash"]])
    if salt == 84710:
        tx = rpc("eth_getTransactionByHash", [l["transactionHash"]])
        out["events"].append({"block": int(l["blockNumber"], 16), "tx": l["transactionHash"], "from": tx["from"], "to": tx["to"], "tickLower": lo, "tickUpper": hi, "liquidityDelta": dl})
out["allPositionsOfPool"] = allpos
out["ownerNow"] = "0x" + rpc("eth_call", [{"to": POSM, "data": "0x6352211e" + hex(84710)[2:].rjust(64, "0")}, "latest"])[26:]
nft = rpc("eth_getLogs", [{"address": POSM, "topics": [T, None, None, "0x" + hex(84710)[2:].rjust(64, "0")], "fromBlock": hex(21800000), "toBlock": "latest"}])
out["nftTransfers"] = [{"block": int(l["blockNumber"], 16), "from": "0x" + l["topics"][1][26:], "to": "0x" + l["topics"][2][26:], "tx": l["transactionHash"]} for l in nft]
per = {}
for s in hist["rebases"]:
    k = s["block"] // 250000 * 250000
    a = per.setdefault(k, {"falls": 0, "rises": 0, "sumFalls": 0, "sumRises": 0, "maxBefore": 0})
    if s["noTransferChange"] < 0: a["falls"] += 1; a["sumFalls"] += s["noTransferChange"]
    if s["noTransferChange"] > 0: a["rises"] += 1; a["sumRises"] += s["noTransferChange"]
    a["maxBefore"] = max(a["maxBefore"], s["before"])
out["fallsByPeriod"] = per
json.dump(out, open(sys.argv[3], "w"), indent=1)
print("owner now", out["ownerNow"]); print("nft transfers", out["nftTransfers"])
for e in out["events"]: print(e)
print("positions of the pool:", len(allpos), "ModifyLiquidity logs", len(logs))
for k, v in sorted(per.items()): print(k, v)
