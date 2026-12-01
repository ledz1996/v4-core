"""Tie one MegaETH header to a root claim stored on Ethereum. The output root of an OP Stack block after Isthmus is
keccak(0 || stateRoot || withdrawalsRoot || blockHash), where withdrawalsRoot is the header field. Usage: python3 mega_l1_anchor.py <out.json>"""
import sys, json
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from htlib import rpc, keccak, h2b, header_hash
L1S = ["https://ethereum-rpc.publicnode.com", "https://eth.llamarpc.com", "https://eth.drpc.org"]
L2S = ["https://mainnet.megaeth.com/rpc", "https://megaeth.drpc.org"]
PORTAL = "0x7f82f57F0Dd546519324392e408b01fcC7D709e8"
def call(u, to, data, tag):
    r = rpc(u, "eth_call", [{"to": to, "data": data}, tag])
    return r.get("result"), r.get("error")
res = {"portal": PORTAL}
fin = None
for u in L1S:
    b = rpc(u, "eth_getBlockByNumber", ["finalized", False]).get("result")
    if b: fin = b; l1 = u; break
tag = fin["number"]; res["l1Block"] = int(tag, 16); res["l1Hash"] = fin["hash"]; res["l1HashRecomputed"] = header_hash(fin) == fin["hash"]
res["l1HashOther"] = {u: (rpc(u, "eth_getBlockByNumber", [tag, False]).get("result") or {}).get("hash") for u in L1S if u != l1}
f, e = call(l1, PORTAL, "0xf2b4e617", tag); factory = "0x" + f[-40:]; res["factory"] = factory
rg, _ = call(l1, PORTAL, "0x3c9f397c", tag); res["respectedGameType"] = int(rg, 16) if rg and rg != "0x" else None
n = int(call(l1, factory, "0x4d1975b4", tag)[0], 16); res["gameCount"] = n
games = []
for idx in range(n - 1, max(n - 13, -1), -1):
    g, _ = call(l1, factory, "0xbb8aa1fc" + "%064x" % idx, tag)
    gt, ts, proxy = int(g[2:66], 16), int(g[66:130], 16), "0x" + g[-40:]
    rc, _ = call(l1, proxy, "0xbcef3b55", tag); bn, er = call(l1, proxy, "0x8b85902b", tag); st, _ = call(l1, proxy, "0x200d2ed2", tag)
    games.append({"index": idx, "gameType": gt, "created": ts, "proxy": proxy, "rootClaim": rc, "l2BlockNumber": int(bn, 16) if bn and bn != "0x" else None, "status": int(st, 16) if st and st != "0x" else None})
res["games"] = games
for g in games:
    if g["l2BlockNumber"] is None: continue
    hs = {}
    for u in L2S:
        h = rpc(u, "eth_getBlockByNumber", [hex(g["l2BlockNumber"]), False]).get("result")
        if h: hs[u] = h
    if not hs: continue
    h = next(iter(hs.values()))
    root = "0x" + keccak(b"\x00" * 32 + h2b(h["stateRoot"]) + h2b(h["withdrawalsRoot"]) + h2b(h["hash"])).hex()
    g["l2Hash"] = h["hash"]; g["l2HashRecomputed"] = header_hash(h) == h["hash"]; g["outputRootFromHeader"] = root; g["equalsRootClaim"] = root == g["rootClaim"]
    g["l2Endpoints"] = {u: x["hash"] for u, x in hs.items()}; g["l2BaseFee"] = int(h["baseFeePerGas"], 16); g["l2Timestamp"] = int(h["timestamp"], 16)
    res["anchorHeader"] = h
    if g["equalsRootClaim"]: res["anchor"] = g; break
json.dump(res, open(sys.argv[1], "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k != "anchorHeader"}, indent=1)[:5000])
