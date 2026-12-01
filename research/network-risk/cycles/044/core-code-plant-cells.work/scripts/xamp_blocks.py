"""For every block of the history file in which the token moved to or from the PoolManager: rebuild the header hash,
rebuild the receipts root from all receipts of the block, and print the transactions that moved the token: sender,
target, the PoolManager logs in them and the token transfers. Header hashes are compared across endpoints.
Usage: python3 -I xamp_blocks.py <scriptsdir> <history.json> <out.json>"""
import sys, json
sys.path.insert(0, sys.argv[1])
from rpc import call
from ethlib import header_hash, receipts_root
URLS = ["https://gateway.tenderly.co/public/mainnet", "https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io", "https://ethereum-rpc.publicnode.com"]
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
TOPICS = {"0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec": "ModifyLiquidity",
          "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f": "Swap",
          "0x1b3d7edb2e9c0b0e7c525b20aaaef0f5940d2ed71663c7d39266ecafac728859": "ERC6909 Transfer",
          "0xdd466e674ea557f56295e2d0218a125ea4b4f0f6f3307b95f85e6110838d6438": "Initialize",
          "0x29ef05caaff9404b7cb6d1c0e9bbae9eaa7ab2541feba1a9c4248594c08156cb": "Donate"}
def rpc(url, m, p):
    for _ in range(3):
        r = call(url, m, p, 90)
        if "result" in r and r["result"] is not None: return r["result"]
        last = r
    raise RuntimeError(url + " " + m + " " + json.dumps(last)[:200])
hist = json.load(open(sys.argv[2])); token = hist["token"]
moves = hist["transfersOut"] + hist["transfersIn"]
blocks = sorted({int(l["blockNumber"], 16) for l in moves})
out = []
for n in blocks:
    e = {"block": n}
    hdr = rpc(URLS[0], "eth_getBlockByNumber", [hex(n), False])
    e["hash"] = hdr["hash"]; e["headerHashRebuilt"] = header_hash(hdr) == hdr["hash"]
    e["sameHashAt"] = {}
    for u in URLS[1:]:
        try: e["sameHashAt"][u] = rpc(u, "eth_getBlockByNumber", [hex(n), False])["hash"] == hdr["hash"]
        except Exception as ex: e["sameHashAt"][u] = "refused: " + str(ex)[:120]
    rs = None
    for u in URLS:
        try:
            rs = rpc(u, "eth_getBlockReceipts", [hex(n)]); e["receiptsFrom"] = u; break
        except Exception as ex: e.setdefault("receiptRefusals", []).append(str(ex)[:160])
    e["receipts"] = len(rs); e["receiptsRootRebuilt"] = receipts_root(rs) == hdr["receiptsRoot"]
    e["txs"] = []
    for r in rs:
        tl = [l for l in r["logs"] if l["address"].lower() == token and l["topics"][0] == T and (PM[2:] in l["topics"][1] or PM[2:] in l["topics"][2])]
        if not tl: continue
        pml = [TOPICS.get(l["topics"][0], l["topics"][0]) for l in r["logs"] if l["address"].lower() == PM]
        pmd = [{"event": TOPICS.get(l["topics"][0], l["topics"][0]), "topics": l["topics"], "data": l["data"]} for l in r["logs"] if l["address"].lower() == PM]
        e["txs"].append({"hash": r["transactionHash"], "from": r["from"], "to": r["to"], "status": r["status"],
                         "tokenMoves": [{"from": "0x" + l["topics"][1][26:], "to": "0x" + l["topics"][2][26:], "amount": int(l["data"], 16)} for l in tl],
                         "poolManagerEvents": pml, "poolManagerLogs": pmd,
                         "allTokenLogsInTx": len([l for l in r["logs"] if l["address"].lower() == token])})
    out.append(e)
    print(n, e["hash"][:18], "header", e["headerHashRebuilt"], "receipts root", e["receiptsRootRebuilt"], "of", e["receipts"], "same hash", e["sameHashAt"])
    for t in e["txs"]:
        print("   tx", t["hash"], "from", t["from"], "to", t["to"], t["tokenMoves"], t["poolManagerEvents"])
json.dump(out, open(sys.argv[3], "w"), indent=1)
