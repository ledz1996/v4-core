"""X Layer: show that the header the PoolManager proof was checked against descends from a block whose output root
is the rootClaim of a type 42 game on Ethereum. This is weaker than a tie of the proven block itself (a later block
commits to earlier ones, an earlier one says nothing about later ones) and is recorded as such.
Usage: x_descend.py out/x_descend.json"""
import sys, json, concurrent.futures as cf
import vlib as v, l1q
P = l1q.PROV[:2]; DGF = "0x9D4c8FAEadDdDeeE1Ed0c92dAbAD815c2484f675"; L2 = ["https://rpc.xlayer.tech", "https://xlayer.drpc.org"]
x3 = json.load(open("out/r3_xlayer.json")); T = x3["block"]; hashT = x3["headerHashRecomputed"]
bn = int(v.rpc(P[0], "eth_blockNumber", []), 16) - 4; B = hex(bn)
n = int(l1q.one(DGF, "gameCount()", (), B, P)[0], 16); g = None
for i in range(n - 1, n - 40, -1):
    r, same = l1q.one(DGF, "gameAtIndex(uint256)", (i,), B, P)
    if not same or int(r[2:66], 16) != 42: continue
    px = "0x" + r[-40:]; l2 = int(l1q.one(px, "l2BlockNumber()", (), B, P)[0], 16)
    if l2 <= T: g = (i, px, l2); break
i, px, G = g
root, _ = l1q.one(px, "rootClaim()", (), B, P); st, _ = l1q.one(px, "status()", (), B, P)
def hdr(k):
    for u in L2:
        try:
            h = v.rpc(u, "eth_getBlockByNumber", [hex(k), False], tries=4)
            if h: return h
        except Exception: pass
    raise RuntimeError("no header %d" % k)
with cf.ThreadPoolExecutor(6) as ex: hs = list(ex.map(hdr, range(G, T + 1)))
ok = all(v.header_hash(a).hex() == a["hash"][2:] and b["parentHash"] == a["hash"] for a, b in zip(hs, hs[1:])) and v.header_hash(hs[-1]).hex() == hs[-1]["hash"][2:]
hG = hs[0]; oroot = "0x" + v.k(bytes(32) + v.hx(hG["stateRoot"]) + v.hx(hG["withdrawalsRoot"]) + v.hx(hG["hash"])).hex()
out = {"l1Block": bn, "l1Hash": v.rpc(P[0], "eth_getBlockByNumber", [B, False])["hash"], "gameIndex": i, "game": px, "gameBlock": G, "gameStatus": int(st, 16), "rootClaim": root,
       "outputRootRecomputed": oroot, "outputRootEqualsRootClaim": oroot == root, "provenBlock": T, "links": len(hs) - 1, "chainOk": ok,
       "provenHeaderIsTheOneUsedForTheProof": hs[-1]["hash"] == hashT, "stateRootOfProvenBlock": hs[-1]["stateRoot"]}
json.dump(out, open(sys.argv[1], "w"), indent=1); print(json.dumps(out, indent=1))
