"""usage: python3 -I pool_summary.py <raw dir> ampl|xamp"""
import sys, json, collections
raw = sys.argv[1]; nm = sys.argv[2]
d = json.load(open(raw + "/pm_pool_logs.json"))
def s(h, bits=256):
    v = int(h, 16); return v - (1 << bits) if v >> (bits - 1) else v
pools = {}
for side in ("0", "1"):
    for l in d[f"init_{nm}{side}"]:
        dd = l["data"][2:]
        pools[l["topics"][1]] = {"id": l["topics"][1], "block": int(l["blockNumber"], 16), "tx": l["transactionHash"], "tokenSide": int(side), "currency0": "0x" + l["topics"][2][26:], "currency1": "0x" + l["topics"][3][26:],
            "fee": int(dd[0:64], 16), "tickSpacing": s(dd[64:128]), "hooks": "0x" + dd[128+24:192], "sqrtPriceX96": int(dd[192:256], 16), "tick": s(dd[256:320]), "positions": collections.OrderedDict(), "modifies": [], "swaps": 0, "tokenSwapNet": 0, "lastSwapBlock": None}
for l in sorted(d[f"{nm}_modify"], key=lambda l: (int(l["blockNumber"], 16), int(l["logIndex"], 16))):
    p = pools[l["topics"][1]]; dd = l["data"][2:]
    key = ("0x" + l["topics"][2][26:], s(dd[0:64]), s(dd[64:128]), "0x" + dd[192:256])
    ld = s(dd[128:192]); p["positions"][key] = p["positions"].get(key, 0) + ld
    p["modifies"].append({"block": int(l["blockNumber"], 16), "tx": l["transactionHash"], "sender": key[0], "tickLower": key[1], "tickUpper": key[2], "salt": int(key[3], 16), "liquidityDelta": ld})
for l in sorted(d[f"{nm}_swap"], key=lambda l: (int(l["blockNumber"], 16), int(l["logIndex"], 16))):
    p = pools[l["topics"][1]]; dd = l["data"][2:]
    a = (s(dd[0:64]), s(dd[64:128]))
    p["swaps"] += 1; p["tokenSwapNet"] += a[p["tokenSide"]]; p["lastSwapBlock"] = int(l["blockNumber"], 16)
    p["lastSqrtPriceX96"] = int(dd[128:192], 16); p["lastLiquidity"] = int(dd[192:256], 16); p["lastTick"] = s(dd[256:320])
outp = []
for p in sorted(pools.values(), key=lambda p: p["block"]):
    live = {k: v for k, v in p["positions"].items() if v != 0}
    print("-" * 90)
    print("pool", p["id"], "init block", p["block"], "c0", p["currency0"], "c1", p["currency1"], "fee", p["fee"], "ts", p["tickSpacing"], "hooks", p["hooks"], "initTick", p["tick"])
    print("   modifies", len(p["modifies"]), "swaps", p["swaps"], "swapper net of token (positive means swappers received)", p["tokenSwapNet"], "last swap", p["lastSwapBlock"], "lastTick", p.get("lastTick"), "lastLiquidity", p.get("lastLiquidity"))
    for m in p["modifies"]: print("     ", m["block"], m["tx"][:12], m["sender"][:10], m["tickLower"], m["tickUpper"], "salt", m["salt"], "dL", m["liquidityDelta"])
    print("   positions with liquidity left:", [(k[1], k[2], int(k[3], 16), v) for k, v in live.items()])
    q = dict(p); q["positions"] = [{"sender": k[0], "tickLower": k[1], "tickUpper": k[2], "salt": k[3], "liquidity": v} for k, v in p["positions"].items()]
    outp.append(q)
json.dump(outp, open(raw + f"/{nm}_pools.json", "w"), indent=1)
