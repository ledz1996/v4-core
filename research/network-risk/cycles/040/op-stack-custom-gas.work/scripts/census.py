"""Census of the newest dispute games of a chain on Ethereum, and the anchor game tied to its L2 header.
Usage: census.py <celo|xlayer> <n> <out.json>"""
import sys, json, concurrent.futures as cf; sys.path.insert(0, "scripts")
from lib import *
E = "https://ethereum-rpc.publicnode.com"; E2 = "https://rpc.mevblocker.io"
CH = {"celo": {"l2": "https://forno.celo.org", "dgf": "0xfbac162162f4009bb007c6debc36b1dac10af683", "asr": "0x8fe58d2168b5412cf1bd212ce6137f8b7300222d"},
      "xlayer": {"l2": "https://rpc.xlayer.tech", "dgf": "0x9d4c8faeaddddeee1ed0c92dabad815c2484f675", "asr": "0x000590bb65ab1864a7ad46d6b957cc9a4f2c149d"}}
sel = lambda s: h(keccak(s.encode())[:4])
name, n, outp = sys.argv[1], int(sys.argv[2]), sys.argv[3]; C = CH[name]
L1 = rpc(E, "eth_getBlockByNumber", ["finalized", False]); n1 = L1["number"]
def call(to, sig, args="", url=E):
    try: return rpc(url, "eth_call", [{"to": to, "data": sel(sig) + args}, n1], tries=3)
    except Exception as e: return None
count = q(call(C["dgf"], "gameCount()"))
def game(i):
    b = hx(call(C["dgf"], "gameAtIndex(uint256)", i.to_bytes(32, "big").hex())); p = "0x" + b[76:96].hex()
    g = {"index": i, "gameType": int.from_bytes(b[0:32], "big"), "createdAt": int.from_bytes(b[32:64], "big"), "proxy": p}
    x = call(p, "l2SequenceNumber()") or call(p, "l2BlockNumber()"); g["l2Block"] = q(x) if x else None
    g["status"] = q(call(p, "status()")); g["creator"] = "0x" + call(p, "gameCreator()")[-40:]; g["rootClaim"] = call(p, "rootClaim()")
    cd = call(p, "claimData()")
    if cd:
        b = hx(cd); g["claimData"] = {"parentIndex": int.from_bytes(b[0:32], "big"), "counteredBy": "0x" + b[44:64].hex(), "prover": "0x" + b[76:96].hex(), "claim": h(b[96:128]), "proposalStatus": int.from_bytes(b[128:160], "big"), "deadline": int.from_bytes(b[160:192], "big")}
    ra = call(p, "resolvedAt()"); g["resolvedAt"] = q(ra) if ra else None
    return g
with cf.ThreadPoolExecutor(4) as ex: games = list(ex.map(game, range(count - n, count)))
out = {"chain": name, "l1Block": q(n1), "l1Hash": L1["hash"], "provider": E, "client": rpc(E, "web3_clientVersion", []), "gameCount": count, "games": games}
agg = {"types": {}, "creators": {}, "status": {}, "proposalStatus": {}, "challenged": 0, "provers": {}}
for g in games:
    agg["types"][g["gameType"]] = agg["types"].get(g["gameType"], 0) + 1; agg["creators"][g["creator"]] = agg["creators"].get(g["creator"], 0) + 1
    agg["status"][g["status"]] = agg["status"].get(g["status"], 0) + 1
    cd = g.get("claimData")
    if cd:
        agg["proposalStatus"][cd["proposalStatus"]] = agg["proposalStatus"].get(cd["proposalStatus"], 0) + 1
        if int(cd["counteredBy"], 16): agg["challenged"] += 1
        if int(cd["prover"], 16): agg["provers"][cd["prover"]] = agg["provers"].get(cd["prover"], 0) + 1
l2 = [g["l2Block"] for g in games if g["l2Block"]]; ts = [g["createdAt"] for g in games]
agg["l2BlockStep"] = sorted({b - a for a, b in zip(l2, l2[1:])})[:8]; agg["secondsBetweenGames"] = {"min": min(b - a for a, b in zip(ts, ts[1:])), "max": max(b - a for a, b in zip(ts, ts[1:]))}
agg["resolveDelaySeconds"] = sorted({g["resolvedAt"] - g["createdAt"] for g in games if g["resolvedAt"]})[:3] + sorted({g["resolvedAt"] - g["createdAt"] for g in games if g["resolvedAt"]})[-3:]
out["aggregate"] = agg
# the anchor game tied to its L2 header
ag = "0x" + call(C["asr"], "anchorGame()")[-40:]; ar = call(C["asr"], "getAnchorRoot()"); root = ar[:66]; blk = q("0x" + ar[66:])
hd = rpc(C["l2"], "eth_getBlockByNumber", [hex(blk), False], accept_null=False)
o = keccak(bytes(32) + hx(hd["stateRoot"]) + hx(hd["withdrawalsRoot"]) + hx(hd["hash"]))
out["anchor"] = {"game": ag, "root": root, "l2Block": blk, "rootSecondProvider": (call(C["asr"], "getAnchorRoot()", url=E2) or "")[:66], "l2Hash": hd["hash"], "l2HeaderHashRecomputed": h(header_hash(hd)) == hd["hash"],
                 "outputRootRecomputed": h(o), "equal": h(o) == root, "gameStatus": q(call(ag, "status()")), "l2Client": rpc(C["l2"], "web3_clientVersion", [])}
json.dump(out, open(outp, "w"), indent=1)
print(json.dumps(agg)); print(json.dumps(out["anchor"])); print(json.dumps(games[-1]))
