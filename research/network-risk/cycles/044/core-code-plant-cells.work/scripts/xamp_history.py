"""A2, network half, Ethereum: history of the PoolManager's balance of a currency (XAMP by default).
Reads, over a block range: every Transfer log of the token that names the PoolManager, every other log of the token,
every ERC-6909 Transfer log of the PoolManager for the token id, balanceOf(PoolManager) one block before and at each
block that has such a log, and then accounts for every change of the balance: by transfers, or with no transfer.
Read-only JSON-RPC. Usage: python3 -I xamp_history.py <scriptsdir> <out.json> <token> <from> <to> [rpc]"""
import sys, json
sys.path.insert(0, sys.argv[1])
from rpc import call
OUT, TOKEN, LO, HI = sys.argv[2], sys.argv[3].lower(), int(sys.argv[4]), int(sys.argv[5])
URL = sys.argv[6] if len(sys.argv) > 6 else "https://gateway.tenderly.co/public/mainnet"
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
T6909 = "0x1b3d7edb2e9c0b0e7c525b20aaaef0f5940d2ed71663c7d39266ecafac728859"  # Transfer(address,address,address,uint256,uint256)
pad = "0x" + "0" * 24 + PM[2:]
tid = "0x" + "0" * 24 + TOKEN[2:]
def rpc(m, p):
    for _ in range(4):
        r = call(URL, m, p)
        if "result" in r: return r["result"]
        last = r
    raise RuntimeError(json.dumps(last)[:300])
def logs(flt, lo, hi, step=10000):
    out = []
    a = lo
    while a <= hi:
        b = min(hi, a + step - 1)
        f = dict(flt); f["fromBlock"] = hex(a); f["toBlock"] = hex(b)
        out += rpc("eth_getLogs", [f]); a = b + 1
    return out
def bal(n):
    return int(rpc("eth_call", [{"to": TOKEN, "data": "0x70a08231" + pad[2:]}, hex(n)]), 16)
res = {"rpc": URL, "token": TOKEN, "from": LO, "to": HI}
out_logs = logs({"address": TOKEN, "topics": [T, pad]}, LO, HI)
in_logs = logs({"address": TOKEN, "topics": [T, None, pad]}, LO, HI)
all_logs = logs({"address": TOKEN}, LO, HI)
claim_logs = logs({"address": PM, "topics": [T6909, None, None, tid]}, LO, HI)
res["transfersOut"] = out_logs; res["transfersIn"] = in_logs; res["claimLogs"] = claim_logs
other = [l for l in all_logs if l["topics"][0] != T]
res["tokenLogsTotal"] = len(all_logs); res["tokenNonTransferLogs"] = other
blocks = sorted({int(l["blockNumber"], 16) for l in out_logs + in_logs + other})
res["blocksWithEvents"] = blocks
steps = []
prev_block, prev_bal = LO, bal(LO)
res["balanceAtFrom"] = prev_bal
for n in blocks:
    if n <= LO: continue
    before = bal(n - 1); after = bal(n)
    tin = sum(int(l["data"], 16) for l in in_logs if int(l["blockNumber"], 16) == n)
    tout = sum(int(l["data"], 16) for l in out_logs if int(l["blockNumber"], 16) == n)
    steps.append({"block": n, "before": before, "after": after, "transferIn": tin, "transferOut": tout,
                  "unexplained": (after - before) - (tin - tout), "driftSincePrevEvent": before - prev_bal,
                  "txs": sorted({l["transactionHash"] for l in out_logs + in_logs + other if int(l["blockNumber"], 16) == n}),
                  "nonTransferTopics": sorted({l["topics"][0] for l in other if int(l["blockNumber"], 16) == n})})
    prev_block, prev_bal = n, after
res["steps"] = steps
res["balanceAtTo"] = bal(HI); res["driftAfterLastEvent"] = res["balanceAtTo"] - prev_bal
json.dump(res, open(OUT, "w"), indent=1)
print("transfers out of the PoolManager", len(out_logs), "in", len(in_logs), "token logs", len(all_logs), "non-transfer token logs", len(other), "claim logs", len(claim_logs))
print("balance at from", res["balanceAtFrom"], "at to", res["balanceAtTo"], "drift after last event", res["driftAfterLastEvent"])
for s in steps:
    print(s["block"], "before", s["before"], "after", s["after"], "in", s["transferIn"], "out", s["transferOut"], "unexplained", s["unexplained"], "drift", s["driftSincePrevEvent"], len(s["txs"]), "txs", s["nonTransferTopics"])
