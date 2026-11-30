"""Tie a Celo L2 block to an output root stored on Ethereum.
1. Find the dispute game (of the portal's respected type) with the smallest l2BlockNumber G >= N.
2. Recompute the output root keccak(0 ++ stateRoot(G) ++ storageRoot(L2ToL1MessagePasser at G, by account proof) ++ hash(G)) and compare with the game's rootClaim read from two Ethereum providers.
3. Walk parent hashes from G back to N, recomputing every header hash from its fields.
Usage: l1tie.py <out.json> <N> [<N> ...]"""
import sys, json, concurrent.futures as cf
import vlib as v, l1q
P = l1q.PROV[:2]
DGF = "0xFbAC162162f4009Bb007C6DeBC36B1dAC10aF683"; PORTAL = "0xc5c5D157928BDBD2ACf6d0777626b6C75a9EAEDC"
L2P, L2H = "https://celo.drpc.org", ["https://celo-rpc.publicnode.com", "https://rpc.ankr.com/celo"]
MP = "0x4200000000000000000000000000000000000016"
B = None
def game(i):
    r, same = l1q.one(DGF, "gameAtIndex(uint256)", (i,), B, P); assert same, r
    return int(r[2:66], 16), int(r[66:130], 16), "0x" + r[-40:]
_l2 = {}
def l2of(i):
    if i not in _l2:
        t, ts, px = game(i); r, same = l1q.one(px, "l2BlockNumber()", (), B, P); assert same
        _l2[i] = (int(r, 16), t, px)
    return _l2[i]
def hdr(n):
    last = None
    for u in L2H:
        try:
            h = v.rpc(u, "eth_getBlockByNumber", [hex(n), False], tries=3)
            if h: return h
        except Exception as e: last = e
    raise last
def tie(N, rgt, count):
    lo, hi = 0, count - 1
    # games are created in increasing l2 block order per type; search on index, skipping other types by local scan
    while lo < hi:
        mid = (lo + hi) // 2
        if l2of(mid)[0] >= N: hi = mid
        else: lo = mid + 1
    i = lo
    while l2of(i)[1] != rgt or l2of(i)[0] < N: i += 1
    G, t, px = l2of(i)
    out = {"N": N, "gameIndex": i, "gameType": t, "gameProxy": px, "G": G}
    if G - N > 20000:
        out.update({"skipped": "the first game of the respected type at or above N is %d blocks above it" % (G - N), "chainOk": False, "outputRootEqualsRootClaim": None, "chainLinks": 0, "status()": "0x0", "hashN": None})
        return out
    for s in ["rootClaim()", "status()", "gameCreator()", "createdAt()", "resolvedAt()"]:
        r, same = l1q.one(px, s, (), B, P); out[s] = r if same else "DIFF"
    hG = v.rpc(L2P, "eth_getBlockByNumber", [hex(G), False], tries=8)
    assert v.header_hash(hG).hex() == hG["hash"][2:]
    try:
        p = v.rpc(L2P, "eth_getProof", [MP, [], hex(G)], tries=3)
        acct = v.prove_account(v.hx(hG["stateRoot"]), v.hx(MP), p["accountProof"])
        out["messagePasserRootFrom"] = "account proof against the header state root"
    except Exception as e:
        # outside the proof window: after Isthmus the header field withdrawalsRoot is the message passer storage root,
        # and it is covered by the header hash, which enters the output root
        acct = {"storageRoot": v.hx(hG["withdrawalsRoot"])}
        out["messagePasserRootFrom"] = "header withdrawalsRoot (no proof served at this depth: %s)" % str(e)[:80]
    oroot = v.k(bytes(32) + v.hx(hG["stateRoot"]) + acct["storageRoot"] + v.hx(hG["hash"]))
    out["outputRootRecomputed"] = "0x" + oroot.hex(); out["hashG"] = hG["hash"]; out["stateRootG"] = hG["stateRoot"]
    out["messagePasserStorageRoot"] = "0x" + acct["storageRoot"].hex()
    out["outputRootEqualsRootClaim"] = out["outputRootRecomputed"] == out["rootClaim()"]
    # hash chain G -> N
    with cf.ThreadPoolExecutor(8) as ex: hs = list(ex.map(hdr, range(N, G)))
    hs.append(hG); ok = True
    for a, b in zip(hs, hs[1:]):
        if v.header_hash(a).hex() != a["hash"][2:] or b["parentHash"] != a["hash"]: ok = False; break
    out["chainLinks"] = len(hs) - 1; out["chainOk"] = ok; out["hashN"] = hs[0]["hash"]; out["stateRootN"] = hs[0]["stateRoot"]; out["receiptsRootN"] = hs[0]["receiptsRoot"]
    out["hashNminus1"] = hs[0]["parentHash"]
    return out
if __name__ == "__main__":
    bn = int(v.rpc(P[0], "eth_blockNumber", []), 16) - 4; B = hex(bn)
    res = {"l1Block": bn, "l1Hash": {u: v.rpc(u, "eth_getBlockByNumber", [B, False])["hash"] for u in P}, "l1Builds": {u: v.rpc(u, "web3_clientVersion", []) for u in P}}
    rgt, same = l1q.one(PORTAL, "respectedGameType()", (), B, P); res["respectedGameType"] = int(rgt, 16)
    cnt, _ = l1q.one(DGF, "gameCount()", (), B, P); res["gameCount"] = int(cnt, 16)
    res["ties"] = []
    for N in sys.argv[2:]:
        t = tie(int(N), res["respectedGameType"], res["gameCount"]); res["ties"].append(t)
        print(json.dumps({k_: t.get(k_) for k_ in ("N", "gameIndex", "gameType", "G", "status()", "outputRootEqualsRootClaim", "chainLinks", "chainOk", "hashN", "skipped")}), flush=True)
        json.dump(res, open(sys.argv[1], "w"), indent=1)
