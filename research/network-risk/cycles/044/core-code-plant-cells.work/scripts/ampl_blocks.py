"""For the blocks given: rebuild the header hash and the receipts root from all receipts, then print every
transaction of the block that moved AMPL to or from the PoolManager or carried an AMPL LogRebase: index, sender,
target, the PoolManager events in it (decoded Swap and ModifyLiquidity) and the AMPL transfers that name the
PoolManager. Usage: python3 -I ampl_blocks.py <scriptsdir> <out.json> <block> [block ...]"""
import sys, json, os
sys.path.insert(0, sys.argv[1])
from rpc import call
from ethlib import header_hash, receipts_root
URLS = ["https://gateway.tenderly.co/public/mainnet", "https://rpc.mevblocker.io", "https://ethereum-rpc.publicnode.com"]
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"; TOKEN = "0xd46ba6d942050d489dbd938a2c909a5d5039a161"
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
REB = "0x72725a3b1e5bd622d6bcd1339bb31279c351abe8f541ac7fd320f24e1b1641f2"
ML = "0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec"
SW = "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f"
C6909 = "0x1b3d7edb2e9c0b0e7c525b20aaaef0f5940d2ed71663c7d39266ecafac728859"
def s256(h):
    v = int(h, 16); return v - (1 << 256) if v >> 255 else v
def rpc(url, m, p):
    last = None
    for _ in range(3):
        r = call(url, m, p, 120)
        if "result" in r and r["result"] is not None: return r["result"]
        last = r
    raise RuntimeError(url + " " + m + " " + json.dumps(last)[:200])
out = []
for n in [int(x) for x in sys.argv[3:]]:
    hdr = rpc(URLS[0], "eth_getBlockByNumber", [hex(n), False])
    e = {"block": n, "hash": hdr["hash"], "timestamp": int(hdr["timestamp"], 16), "headerHashRebuilt": header_hash(hdr) == hdr["hash"], "sameHashAt": {}}
    for u in URLS[1:]:
        try: e["sameHashAt"][u] = rpc(u, "eth_getBlockByNumber", [hex(n), False])["hash"] == hdr["hash"]
        except Exception as ex: e["sameHashAt"][u] = "refused: " + str(ex)[:100]
    rs = rpc(URLS[0], "eth_getBlockReceipts", [hex(n)])
    e["receipts"] = len(rs); e["receiptsRootRebuilt"] = receipts_root(rs) == hdr["receiptsRoot"]; e["txs"] = []
    print(n, "header", e["headerHashRebuilt"], "receipts root", e["receiptsRootRebuilt"], "of", len(rs), "same hash", e["sameHashAt"])
    for r in rs:
        moves = [l for l in r["logs"] if l["address"].lower() == TOKEN and l["topics"][0] == T and (PM[2:] in l["topics"][1] or PM[2:] in l["topics"][2])]
        reb = [l for l in r["logs"] if l["address"].lower() == TOKEN and l["topics"][0] == REB]
        if not moves and not reb and r["transactionHash"] not in os.environ.get("EXTRA_TX", ""): continue
        t = {"index": int(r["transactionIndex"], 16), "hash": r["transactionHash"], "from": r["from"], "to": r["to"], "status": r["status"], "gasUsed": int(r["gasUsed"], 16)}
        t["rebase"] = [{"epoch": int(l["topics"][1], 16), "totalSupply": int(l["data"], 16)} for l in reb]
        t["amplMoves"] = [{"dir": "out" if PM[2:] in l["topics"][1] else "in", "counterparty": "0x" + (l["topics"][2] if PM[2:] in l["topics"][1] else l["topics"][1])[26:], "amount": int(l["data"], 16)} for l in moves]
        ev = []
        for l in r["logs"]:
            if l["address"].lower() != PM: continue
            d = l["data"][2:]
            if l["topics"][0] == SW:
                ev.append({"event": "Swap", "pool": l["topics"][1], "sender": "0x" + l["topics"][2][26:], "amount0": s256(d[0:64]), "amount1": s256(d[64:128])})
            elif l["topics"][0] == ML:
                ev.append({"event": "ModifyLiquidity", "pool": l["topics"][1], "sender": "0x" + l["topics"][2][26:], "tickLower": s256(d[0:64]), "tickUpper": s256(d[64:128]), "liquidityDelta": s256(d[128:192])})
            elif l["topics"][0] == C6909:
                ev.append({"event": "ERC6909 Transfer", "from": "0x" + l["topics"][1][26:], "to": "0x" + l["topics"][2][26:], "id": l["topics"][3], "amount": int(d[64:128], 16)})
            else: ev.append({"event": l["topics"][0]})
        t["usdcMoves"] = [{"from": "0x" + l["topics"][1][26:], "to": "0x" + l["topics"][2][26:], "amount": int(l["data"], 16)} for l in r["logs"] if l["address"].lower() == "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48" and l["topics"][0] == T and (PM[2:] in l["topics"][1] or PM[2:] in l["topics"][2])]
        t["poolManagerEvents"] = ev
        e["txs"].append(t)
        print("  tx", t["index"], t["hash"], "from", t["from"], "to", t["to"], "rebase", t["rebase"], "moves", [(m["dir"], m["counterparty"][:10], m["amount"] / 1e9) for m in t["amplMoves"]], "usdc", [(m["from"][:10], m["to"][:10], m["amount"] / 1e6) for m in t["usdcMoves"]])
        for x in ev: print("      ", {k: (v if k != "pool" else v[:12]) for k, v in x.items()})
    out.append(e)
json.dump(out, open(sys.argv[2], "w"), indent=1)
