"""Tie one L2 header per chain to a root claim stored on Ethereum.
For each chain take the newest dispute games read by l1_games.py, fetch the L2 header the claim names (by number, or by
timestamp for super root games), recompute the header hash and the output root
keccak256(0x00..00 || stateRoot || withdrawalsRoot || blockHash) and compare with the claim, directly or as a super root
keccak256(0x01 || timestamp || chainId || outputRoot ...).
usage: python3 -I scripts/anchor.py <chainId> [endpoint-index] [game-offset]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
cid = int(sys.argv[1]); ei = int(sys.argv[2]) if len(sys.argv) > 2 else 0; off = int(sys.argv[3]) if len(sys.argv) > 3 else 0
url = CHAINS[cid]["rpc"][ei]
games = load("l1_games.json")
g = games[str(cid)]["games"][off]
OP = "https://mainnet.optimism.io"

def output_root(h):
    assert b2h(header_hash(h)) == h["hash"], "header hash"
    return keccak(b"\0" * 32 + h2b(h["stateRoot"]) + h2b(h["withdrawalsRoot"]) + h2b(h["hash"]))

def block_at_ts(u, ts):
    """last block with timestamp <= ts"""
    hi = rpc(u, "eth_getBlockByNumber", ["latest", False]); hn, ht = int(hi["number"], 16), int(hi["timestamp"], 16)
    lo_n = 0
    # estimate with the block time of the newest 1000 blocks
    b2 = rpc(u, "eth_getBlockByNumber", [hex(hn - 1000), False]); bt = (ht - int(b2["timestamp"], 16)) / 1000
    n = hn - int((ht - ts) / bt)
    for _ in range(40):
        h = rpc(u, "eth_getBlockByNumber", [hex(n), False]); t = int(h["timestamp"], 16)
        if t <= ts:
            nx = rpc(u, "eth_getBlockByNumber", [hex(n + 1), False])
            if int(nx["timestamp"], 16) > ts: return h
            n += max(1, int((ts - t) / bt))
        else:
            n -= max(1, int((t - ts) / bt))
    raise RuntimeError("no block at ts")

res = {"chainId": cid, "url": url, "game": g, "l1Block": games["l1Block"], "l1HashByEndpoint": games["l1HashByEndpoint"]}
claim = g["rootClaim"].lower()
if isinstance(g.get("l2BlockNumber"), int) or g["gameType"] in (621,):
    n = g["l2BlockNumber"] if isinstance(g.get("l2BlockNumber"), int) else g["l2SequenceNumber"]
    h = rpc(url, "eth_getBlockByNumber", [hex(n), False])
    o = b2h(output_root(h))
    res.update({"kind": "output root by block number", "l2Block": n, "l2Hash": h["hash"], "stateRoot": h["stateRoot"],
                "withdrawalsRoot": h["withdrawalsRoot"], "outputRoot": o, "matches": o == claim})
else:
    ts = g["l2SequenceNumber"]
    h = block_at_ts(url, ts)
    o = output_root(h)
    cands = {}
    def sr(pairs):
        enc = b"\x01" + ts.to_bytes(8, "big") + b"".join(c.to_bytes(32, "big") + r for c, r in sorted(pairs))
        return b2h(keccak(enc))
    cands["super root of this chain only"] = sr([(cid, o)])
    cands["plain output root"] = b2h(o)
    res.update({"kind": "super root by timestamp", "timestamp": ts, "l2Block": int(h["number"], 16), "l2BlockTimestamp": int(h["timestamp"], 16),
                "l2Hash": h["hash"], "stateRoot": h["stateRoot"], "withdrawalsRoot": h["withdrawalsRoot"], "outputRoot": b2h(o)})
    if claim not in cands.values():
        try:
            ho = block_at_ts(OP, ts); oo = output_root(ho)
            cands["super root of chains 10 and %d" % cid] = sr([(10, oo), (cid, o)])
            res["opMainnet"] = {"block": int(ho["number"], 16), "hash": ho["hash"], "outputRoot": b2h(oo), "timestamp": int(ho["timestamp"], 16)}
        except Exception as e:
            res["opMainnetError"] = str(e)[:200]
    res["candidates"] = cands
    res["matches"] = claim in cands.values()
    res["matchedAs"] = [k for k, v in cands.items() if v == claim]
print(json.dumps(res, indent=1))
save(f"anchor_{cid}_{off}.json", res)
