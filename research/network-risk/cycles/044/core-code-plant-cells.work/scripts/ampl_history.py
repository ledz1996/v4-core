"""A2, network half, Ethereum: the PoolManager's balance of a rebasing currency (AMPL by default) across every rebase.
Reads the LogRebase logs of the token, every Transfer log that names the PoolManager, every ERC-6909 Transfer log of
the PoolManager for the token id, every Initialize log of the PoolManager that names the token, and the liquidity of
those pools now. For every rebase block: balanceOf(PoolManager) one block before and at the block, and the part of
the change that no transfer explains. Read-only JSON-RPC.
Usage: python3 -I ampl_history.py <scriptsdir> <out.json> <token> <from> <to> <rebaseTopic> [rpc]"""
import sys, json
sys.path.insert(0, sys.argv[1])
from rpc import call
OUT, TOKEN, LO, HI, RT = sys.argv[2], sys.argv[3].lower(), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
URL = sys.argv[7] if len(sys.argv) > 7 else "https://gateway.tenderly.co/public/mainnet"
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"
STATEVIEW = "0x7ffe42c4a5deea5b0fec41c94c136cf115597227"
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
T6909 = "0x1b3d7edb2e9c0b0e7c525b20aaaef0f5940d2ed71663c7d39266ecafac728859"
TINIT = "0xdd466e674ea557f56295e2d0218a125ea4b4f0f6f3307b95f85e6110838d6438"
pad = "0x" + "0" * 24 + PM[2:]
tid = "0x" + "0" * 24 + TOKEN[2:]
def rpc(m, p):
    last = None
    for _ in range(5):
        r = call(URL, m, p, 90)
        if "result" in r: return r["result"]
        last = r
    raise RuntimeError(json.dumps(last)[:300])
def logs(flt, lo, hi, step=500000):
    out = []; a = lo
    while a <= hi:
        b = min(hi, a + step - 1)
        f = dict(flt); f["fromBlock"] = hex(a); f["toBlock"] = hex(b)
        try:
            out += rpc("eth_getLogs", [f]); a = b + 1
        except RuntimeError as e:
            if step <= 2000: raise
            step //= 5
    return out
def bal(n):
    return int(rpc("eth_call", [{"to": TOKEN, "data": "0x70a08231" + pad[2:]}, hex(n)]), 16)
res = {"rpc": URL, "token": TOKEN, "from": LO, "to": HI}
tin = logs({"address": TOKEN, "topics": [T, None, pad]}, LO, HI)
tout = logs({"address": TOKEN, "topics": [T, pad]}, LO, HI)
reb = logs({"address": TOKEN, "topics": [RT]}, LO, HI)
claims = logs({"address": PM, "topics": [T6909, None, None, tid]}, LO, HI)
init0 = logs({"address": PM, "topics": [TINIT, None, tid]}, LO, HI)
init1 = logs({"address": PM, "topics": [TINIT, None, None, tid]}, LO, HI)
res["transfersIn"] = len(tin); res["transfersOut"] = len(tout); res["rebaseLogs"] = len(reb); res["claimLogs"] = claims
pools = [l["topics"][1] for l in init0 + init1]
res["pools"] = []
for pid in pools:
    liq = int(rpc("eth_call", [{"to": STATEVIEW, "data": "0xfa6793d5" + pid[2:]}, "latest"]), 16)
    res["pools"].append({"id": pid, "liquidityNow": liq})
net = {}
for l in tin: net[int(l["blockNumber"], 16)] = net.get(int(l["blockNumber"], 16), 0) + int(l["data"], 16)
for l in tout: net[int(l["blockNumber"], 16)] = net.get(int(l["blockNumber"], 16), 0) - int(l["data"], 16)
steps = []
for l in reb:
    n = int(l["blockNumber"], 16)
    b0 = bal(n - 1); b1 = bal(n)
    steps.append({"block": n, "tx": l["transactionHash"], "epoch": int(l["topics"][1], 16) if len(l["topics"]) > 1 else None,
                  "before": b0, "after": b1, "netTransfersInBlock": net.get(n, 0), "noTransferChange": b1 - b0 - net.get(n, 0)})
res["rebases"] = steps
res["balanceNow"] = bal(HI)
falls = [s for s in steps if s["noTransferChange"] < 0]; rises = [s for s in steps if s["noTransferChange"] > 0]
res["summary"] = {"rebases": len(steps), "falls": len(falls), "rises": len(rises),
                  "sumFalls": sum(s["noTransferChange"] for s in falls), "sumRises": sum(s["noTransferChange"] for s in rises),
                  "largestBalanceAtARebase": max([s["before"] for s in steps] or [0]),
                  "largestFall": min([s["noTransferChange"] for s in steps] or [0]),
                  "claimLogs": len(claims), "pools": len(pools), "poolsWithLiquidityNow": sum(1 for p in res["pools"] if p["liquidityNow"] > 0)}
json.dump(res, open(OUT, "w"), indent=1)
print(json.dumps(res["summary"], indent=1)); print("balance now", res["balanceNow"], "transfers in", len(tin), "out", len(tout))
