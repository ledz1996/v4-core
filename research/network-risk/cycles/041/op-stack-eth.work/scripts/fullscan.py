"""Every game of a factory: type, creation time, proxy; for the types asked, claim, sequence number, status, extraData, claim count, creator.
Usage: fullscan.py <chainId> <out.json> <type,type,...>"""
import sys, json; sys.path.insert(0, "scripts")
from lib import *
E = "https://ethereum-rpc.publicnode.com"
ALT = ["https://ethereum-rpc.publicnode.com", "https://rpc.mevblocker.io", "https://eth.drpc.org"]
import os
P = json.load(open("out/l1probe.json")); cid = sys.argv[1]; types = [int(x) for x in sys.argv[3].split(",")]
sel = lambda s: h(keccak(s.encode())[:4])
F = rpc(E, "eth_getBlockByNumber", ["finalized", False]); n1 = F["number"]
def bcall(calls):
    global n1
    time.sleep(0.05)
    for t in range(12):
        u = ALT[t % len(ALT)]
        body = [{"jsonrpc": "2.0", "id": i, "method": "eth_call", "params": [{"to": to, "data": data}, n1]} for i, (to, data) in enumerate(calls)]
        try:
            d = post(u, body, timeout=90)
            if isinstance(d, list) and len(d) == len(calls) and all("result" in x for x in d):
                d.sort(key=lambda x: x["id"]); return [x.get("result") for x in d]
        except Exception as e: pass
        time.sleep(1 + t)
        if t == 5:
            try: n1 = rpc(E, "eth_getBlockByNumber", ["finalized", False])["number"]
            except Exception: pass
    raise RuntimeError("batch")
d = P["chains"][cid]["dgf"]; cnt = q(rpc(E, "eth_call", [{"to": d, "data": sel("gameCount()")}, n1]))
cache = sys.argv[2] + ".index.json"
if os.path.exists(cache): games = json.load(open(cache)); cnt = len(games)
else:
    games = []
    for k in range(0, cnt, 100):
        idx = list(range(k, min(cnt, k + 100)))
        for i, w in zip(idx, bcall([(d, sel("gameAtIndex(uint256)") + format(i, "064x")) for i in idx])):
            b = hx(w); games.append({"index": i, "gameType": int.from_bytes(b[0:32], "big"), "createdAt": int.from_bytes(b[32:64], "big"), "proxy": "0x" + b[76:96].hex()})
    json.dump(games, open(cache, "w"))
sigs = ["rootClaim()", "l2SequenceNumber()", "status()", "resolvedAt()", "gameCreator()", "extraData()", "claimDataLen()"]
sub = [g for g in games if g["gameType"] in types]
calls = [(g["proxy"], sel(s)) for g in sub for s in sigs]; res = []
for k in range(0, len(calls), 35): res += bcall(calls[k:k + 35])
for gi, g in enumerate(sub):
    for si, s in enumerate(sigs): g[s] = res[gi * len(sigs) + si]
from collections import Counter
out = {"chainId": int(cid), "l1Block": q(n1), "l1Hash": F["hash"], "provider": E, "client": rpc(E, "web3_clientVersion", []), "factory": d, "gameCount": cnt,
       "typeCounts": dict(Counter(g["gameType"] for g in games)), "games": games}
json.dump(out, open(sys.argv[2], "w"))
print(cid, cnt, out["typeCounts"], Counter((g["gameType"], g["status()"] and q(g["status()"])) for g in sub))
