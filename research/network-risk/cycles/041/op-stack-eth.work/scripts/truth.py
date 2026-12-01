"""For every game of types 8 and 9 in a full scan: is the claim the output root (or single chain super root) recomputed from the L2
header at the claimed block or timestamp, and how did the game resolve. For challenged games: every claim with its depth.
Usage: truth.py <chainId> <fullscan.json> <out.json>"""
import sys, json; sys.path.insert(0, "scripts")
from lib import *
E = "https://ethereum-rpc.publicnode.com"
GEN = {10: (1686068903, 105235063, 2, "https://optimism-rpc.publicnode.com", "https://mainnet.optimism.io"), 130: (1730748359, 0, 1, "https://mainnet.unichain.org", "https://unichain-rpc.publicnode.com"),
       57073: (1733498411, 0, 1, "https://rpc-gel.inkonchain.com", "https://rpc-qnd.inkonchain.com")}
cid = int(sys.argv[1]); D = json.load(open(sys.argv[2])); t0, n0, bt, L2, L2B = GEN[cid]
sel = lambda s: h(keccak(s.encode())[:4])
head = q(rpc(L2, "eth_blockNumber", []))
games = [g for g in D["games"] if g["gameType"] in (8, 9) and g.get("rootClaim()")]
def want_block(g):
    seq = q(g["l2SequenceNumber()"])
    return (n0 + (seq - t0) // bt) if g["gameType"] == 9 else seq
def batch(url, calls, method):
    body = [{"jsonrpc": "2.0", "id": i, "method": method, "params": p} for i, p in enumerate(calls)]
    for k in range(8):
        for u in ([url, L2B] if method.startswith("eth_getBlock") else [url]):
            try:
                d = post(u, body, timeout=120)
                if isinstance(d, list) and len(d) == len(calls):
                    d.sort(key=lambda x: x["id"]); return [x.get("result") for x in d]
            except Exception as e: pass
        time.sleep(1 + k)
    raise RuntimeError("batch failed")
blocks = sorted(set(b for b in map(want_block, games) if 0 < b <= head)); hdr = {}
HB = 20
for k in range(0, len(blocks), HB):
    for n, r in zip(blocks[k:k + HB], batch(L2, [[hex(n), False] for n in blocks[k:k + HB]], "eth_getBlockByNumber")): hdr[n] = r
F = rpc(E, "eth_getBlockByNumber", ["finalized", False]); n1 = F["number"]
rows = []; hashbad = 0
for g in games:
    b = want_block(g); seq = q(g["l2SequenceNumber()"]); st = q(g["status()"]); r = {"index": g["index"], "type": g["gameType"], "proxy": g["proxy"], "status": st, "creator": "0x" + g["gameCreator()"][-40:], "seq": seq, "l2Block": b, "claims": q(g["claimDataLen()"]), "createdAt": g["createdAt"]}
    hd = hdr.get(b)
    if b > head or not hd: r["truth"] = "no such block at scan time (future or missing)"; r["claimTrue"] = False
    else:
        if h(header_hash(hd)) != hd["hash"]: hashbad += 1
        o = keccak(bytes(32) + hx(hd["stateRoot"]) + hx(hd["withdrawalsRoot"]) + hx(hd["hash"]))
        if g["gameType"] == 9:
            ed = hx(g["extraData()"]); n = int.from_bytes(ed[32:64], "big"); pre = ed[64:64 + n]
            exp = bytes([1]) + seq.to_bytes(8, "big") + cid.to_bytes(32, "big") + o
            r["claimTrue"] = h(keccak(exp)) == g["rootClaim()"]; r["preimageInExtraDataTrue"] = pre == exp; r["tsAligned"] = q(hd["timestamp"]) <= seq < q(hd["timestamp"]) + bt
            r["createdBeforeBlockTime"] = g["createdAt"] < q(hd["timestamp"])
        else: r["claimTrue"] = h(o) == g["rootClaim()"]
    rows.append(r)
# claims of challenged games
ch = [r for r in rows if r["claims"] > 1 or r["status"] == 1]
for r in ch:
    cl = batch(E, [[{"to": r["proxy"], "data": sel("claimData(uint256)") + format(i, "064x")}, n1] for i in range(r["claims"])], "eth_call"); r["claimData"] = []
    for i, w in enumerate(cl):
        bb = hx(w); pos = int.from_bytes(bb[160:192], "big")
        r["claimData"].append({"i": i, "parent": int.from_bytes(bb[0:32], "big") if int.from_bytes(bb[0:32], "big") < 2 ** 31 else -1, "counteredBy": "0x" + bb[44:64].hex(), "claimant": "0x" + bb[76:96].hex(), "claim": h(bb[128:160]), "depth": pos.bit_length() - 1})
    r["maxDepth"] = max(c["depth"] for c in r["claimData"])
from collections import Counter
tab = Counter((r["type"], {0: "in progress", 1: "challenger wins", 2: "defender wins"}[r["status"]], "claim true" if r["claimTrue"] else "claim false") for r in rows)
out = {"chainId": cid, "l1Block": q(n1), "l2Endpoint": L2, "l2Client": rpc(L2, "web3_clientVersion", []), "l2Head": head, "games": len(rows), "headerHashMismatches": hashbad,
       "table": [[list(k), v] for k, v in sorted(tab.items())], "challenged": ch, "rows": rows}
json.dump(out, open(sys.argv[3], "w"))
for k, v in sorted(tab.items()): print(cid, k, v)
print(cid, "challenged games", len(ch), "max depth", Counter(r["maxDepth"] for r in ch), "creators of false claims", Counter(r["creator"] for r in rows if not r["claimTrue"]).most_common(8), "header hash mismatches", hashbad)
