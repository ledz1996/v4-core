"""Newest N games of each factory at one finalized Ethereum block: type, creator, claim, sequence number, status, clocks.
Usage: census.py <out.json> <N> [chainId ...]"""
import sys, json; sys.path.insert(0, "scripts")
from lib import *
E = ["https://ethereum-rpc.publicnode.com", "https://eth.drpc.org"]
P = json.load(open("out/l1probe.json"))
sel = lambda s: h(keccak(s.encode())[:4])
N = int(sys.argv[2]); want = [int(x) for x in sys.argv[3:]] or [int(k) for k in P["chains"]]
F = rpc(E[0], "eth_getBlockByNumber", ["finalized", False]); n1 = F["number"]
def bcall(calls):
    body = [{"jsonrpc": "2.0", "id": i, "method": "eth_call", "params": [{"to": to, "data": data}, n1]} for i, (to, data) in enumerate(calls)]
    for t in range(6):
        try:
            d = post(E[0], body, timeout=90)
            if isinstance(d, list):
                d.sort(key=lambda x: x["id"]); return [x.get("result") for x in d]
        except Exception as e: pass
        time.sleep(1 + t)
    raise RuntimeError("batch")
out = {"l1Block": q(n1), "l1Hash": F["hash"], "provider": E[0], "client": rpc(E[0], "web3_clientVersion", []), "chains": {}}
for cid in want:
    c = P["chains"][str(cid)]; d = c["dgf"]; cnt = q(rpc(E[0], "eth_call", [{"to": d, "data": sel("gameCount()")}, n1]))
    idx = list(range(cnt - 1, max(-1, cnt - 1 - N), -1))
    r = bcall([(d, sel("gameAtIndex(uint256)") + format(i, "064x")) for i in idx]); games = []
    for i, w in zip(idx, r):
        b = hx(w); games.append({"index": i, "gameType": int.from_bytes(b[0:32], "big"), "createdAt": int.from_bytes(b[32:64], "big"), "proxy": "0x" + b[76:96].hex()})
    sigs = ["rootClaim()", "l2SequenceNumber()", "status()", "resolvedAt()", "gameCreator()", "extraData()", "claimDataLen()", "l1Head()", "wasRespectedGameTypeWhenCreated()"]
    calls = [(g["proxy"], sel(s)) for g in games for s in sigs]; res = []
    for k in range(0, len(calls), 90): res += bcall(calls[k:k + 90])
    for gi, g in enumerate(games):
        for si, s in enumerate(sigs): g[s] = res[gi * len(sigs) + si]
    out["chains"][cid] = {"factory": d, "gameCount": cnt, "respected": c["respected"], "games": games}
    from collections import Counter
    print(cid, "count", cnt, "types", Counter(g["gameType"] for g in games), "status", Counter((g["gameType"], g["status()"] and q(g["status()"])) for g in games),
          "creators", Counter((g["gameType"], g["gameCreator()"] and g["gameCreator()"][-40:]) for g in games).most_common(6))
    for g in games[:3] + games[-2:]:
        print("   ", g["index"], g["gameType"], g["createdAt"], g["proxy"], "seq", g["l2SequenceNumber()"] and q(g["l2SequenceNumber()"]), "st", g["status()"] and q(g["status()"]), "claims", g["claimDataLen()"] and q(g["claimDataLen()"]), "root", g["rootClaim()"], "extra", (g["extraData()"] or "")[:300])
json.dump(out, open(sys.argv[1], "w"), indent=1)
