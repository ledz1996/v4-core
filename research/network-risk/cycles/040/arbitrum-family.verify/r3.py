"""R3: bind one mined PoolManager swap and the pool's storage words to the L2 block that the
confirmed assertion commits to. Own trie code (vk.py). usage: r3.py <chainId>"""
import json, sys, subprocess, time
from vk import keccak, rpc, h2b, header_rlp, prove_storage, rlp_enc, trie_root, qty
cid = sys.argv[1]
CFG = {"42161": ("0x360e68faccca8ca495c1b759fd9eee466db9fb32", "https://arb1.arbitrum.io/rpc", ["https://arbitrum-one-rpc.publicnode.com", "https://arbitrum.drpc.org"]),
       "4663": ("0x8366a39cc670b4001a1121b8f6a443a643e40951", "https://rpc.mainnet.chain.robinhood.com", []),
       "99901": ("0xE2e105d3F7209A9DA11f83cCf3E7398a753823F1", "https://rpc.elysium.kinetiq.xyz", [])}
pm, U, others = CFG[cid]
a = json.load(open(f"out/r2c_assertion_{cid}.json"))
committed = a["l2BlockHash"]
SWAP = "0x" + keccak(b"Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)").hex()

def batch(url, calls, timeout=90):
    body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(calls)])
    for t in range(5):
        p = subprocess.run(["curl", "-s", "-m", str(timeout), "-X", "POST", "-H", "content-type: application/json", "--data-binary", "@-", url], input=body.encode(), capture_output=True)
        try:
            d = json.loads(p.stdout)
            if isinstance(d, list) and all("result" in x and x["result"] is not None for x in d):
                d.sort(key=lambda x: x["id"]); return [x["result"] for x in d]
        except Exception: pass
        time.sleep(2 * (t + 1))
    raise RuntimeError("batch failed " + str(p.stdout[:200]))

hB = rpc(U, "eth_getBlockByHash", [committed, False])
assert "0x" + keccak(header_rlp(hB)).hex() == committed
B = int(hB["number"], 16)
res = {"chain": cid, "endpoint": U, "build": rpc(U, "web3_clientVersion", []), "confirmedBlock": B, "confirmedHash": committed, "stateRoot": hB["stateRoot"]}
# newest Swap log at or below B
log = None; hi = B; win = 2000
while log is None and hi > B - 400000:
    lo = hi - win + 1
    try:
        r = rpc(U, "eth_getLogs", [{"address": pm, "fromBlock": hex(lo), "toBlock": hex(hi), "topics": [SWAP]}])
    except Exception as e:
        win = max(100, win // 2); continue
    if r: log = r[-1]
    hi = lo - 1
assert log, "no swap found"
S = int(log["blockNumber"], 16); pool = log["topics"][1]
d = h2b(log["data"]); w = [int.from_bytes(d[i:i + 32], "big") for i in range(0, len(d), 32)]
ev = {"amount0": w[0], "amount1": w[1], "sqrtPriceX96": w[2], "liquidity": w[3], "tick": w[4] & 0xffffff, "fee": w[5]}
res.update({"swapBlock": S, "swapTx": log["transactionHash"], "swapLogIndex": int(log["logIndex"], 16), "pool": pool, "event": {k: hex(v) for k, v in ev.items()}, "blocksBelowConfirmed": B - S})
# header chain S..B
hs = []
for i in range(S, B + 1, 200):
    hs += batch(U, [("eth_getBlockByNumber", [hex(n), False]) for n in range(i, min(i + 200, B + 1))])
prev = None
for h in hs:
    hh = "0x" + keccak(header_rlp(h)).hex()
    assert hh == h["hash"], "header hash"
    if prev is not None: assert h["parentHash"] == prev, "parent link"
    prev = hh
assert prev == committed
res["headerChain"] = {"from": S, "to": B, "headers": len(hs), "linkedToCommittedHash": True}
hS = hs[0]
# a second provider serves the same swap block hash, where one exists
res["swapBlockHashOnOther"] = {}
for o in others:
    try: res["swapBlockHashOnOther"][o] = rpc(o, "eth_getBlockByNumber", [hex(S), False])["hash"] == hS["hash"]
    except Exception as e: res["swapBlockHashOnOther"][o] = "ERR " + str(e)[:60]
# receipts trie of S
rc = rpc(U, "eth_getBlockReceipts", [hex(S)])
pairs = {}; found = False
for i, r in enumerate(rc):
    logs = [[h2b(l["address"]), [h2b(t) for t in l["topics"]], h2b(l["data"])] for l in r["logs"]]
    for l in r["logs"]:
        if l["logIndex"] == log["logIndex"] and l["transactionHash"] == log["transactionHash"]:
            assert l["address"].lower() == pm.lower() and l["topics"] == log["topics"] and l["data"] == log["data"]; found = True
    body = rlp_enc([qty(r["status"]), qty(r["cumulativeGasUsed"]), h2b(r["logsBloom"]), logs])
    ty = int(r.get("type", "0x0"), 16)
    pairs[rlp_enc(qty(hex(i)))] = body if ty == 0 else bytes([ty]) + body
root = "0x" + trie_root(pairs).hex()
res["receipts"] = {"count": len(rc), "recomputedRoot": root, "headerReceiptsRoot": hS["receiptsRoot"], "equal": root == hS["receiptsRoot"], "swapLogInside": found,
                   "types": sorted({r.get("type") for r in rc})}
assert root == hS["receiptsRoot"] and found
# later events of the same pool in (S, B], and later in S
later = []
for i in range(S, B + 1, 2000):
    later += rpc(U, "eth_getLogs", [{"address": pm, "fromBlock": hex(i), "toBlock": hex(min(i + 1999, B)), "topics": [None, pool]}])
later = [l for l in later if (int(l["blockNumber"], 16), int(l["logIndex"], 16)) > (S, int(log["logIndex"], 16))]
res["laterPoolEvents"] = [(int(l["blockNumber"], 16), l["topics"][0][:10]) for l in later]
slot = int.from_bytes(keccak(h2b(pool) + (6).to_bytes(32, "big")), "big")
def cmp(vals):
    s0 = vals[slot]; liq = vals[slot + 3]
    return {"slot0": hex(s0), "liquidityWord": hex(liq), "sqrtPriceEqualsEvent": s0 & ((1 << 160) - 1) == ev["sqrtPriceX96"],
            "tickEqualsEvent": (s0 >> 160) & 0xffffff == ev["tick"], "lpFeeEqualsEvent": (s0 >> 208) & 0xffffff == ev["fee"],
            "liquidityEqualsEvent": liq & ((1 << 128) - 1) == ev["liquidity"]}
def retry(f, n=10):
    last = None
    for t in range(n):
        try: return f(), t + 1
        except Exception as e: last = e; time.sleep(1.5)
    raise last
try:
    (vals, acct), tries = retry(lambda: prove_storage(U, pm, [slot, slot + 3, 0], hex(B), h2b(hB["stateRoot"])))
    res["proofAtConfirmed"] = dict(cmp(vals), account=acct, block=B, requestsNeeded=tries)
except Exception as e:
    res["proofAtConfirmed"] = "unavailable after 10 requests: " + str(e)[-140:]
try:
    (vals, acct), tries = retry(lambda: prove_storage(U, pm, [slot, slot + 3], hex(S), h2b(hS["stateRoot"])))
    res["proofAtSwapBlock"] = dict(cmp(vals), block=S, requestsNeeded=tries)
except Exception as e:
    res["proofAtSwapBlock"] = "unavailable after 10 requests: " + str(e)[-140:]
code = rpc(U, "eth_getCode", [pm, "latest"])
res["codeKeccakLatest"] = keccak(h2b(code)).hex(); res["codeLen"] = len(h2b(code))
json.dump(res, open(f"out/r3_{cid}.json", "w"), indent=1)
print(json.dumps(res, indent=1))
