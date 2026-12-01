"""Read, on Ethereum at the finalized block and from two operators, the newest dispute games of each chain's factory.
usage: python3 -I scripts/l1_games.py"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
PORTAL = {8453: "0x49048044d57e1c92a77f79988d21fa8faf74e97e", 130: "0x0bd48f6b86a26d3a217d0fa6ffe2b491b956a7a2",
          480: "0xd5ec14a83b7d95be1e2ac12523e2dee12cbeea6c", 57073: "0x5d66c1782664115999c47c9fa5cd031f495d3e4f",
          1868: "0x88e529a6ccd302c948689cd5156c83d4614fae92"}
def call(url, to, data, blk):
    return rpc(url, "eth_call", [{"to": to, "data": data}, blk])
out = {}
heads = []
for u in L1_RPC:
    try:
        fb = rpc(u, "eth_getBlockByNumber", ["finalized", False])
        heads.append((u, int(fb["number"], 16), fb["hash"], b2h(header_hash(fb)) == fb["hash"]))
    except Exception as e:
        heads.append((u, None, str(e)[:100], False))
print(heads)
n = min(h[1] for h in heads if h[1]); blk = hex(n)
hs = {}
for u in L1_RPC:
    try: hs[u] = rpc(u, "eth_getBlockByNumber", [blk, False])["hash"]
    except Exception as e: hs[u] = "ERR " + str(e)[:80]
out["l1Block"] = n; out["l1HashByEndpoint"] = hs
print("L1 block", n, hs)
urls = [u for u in L1_RPC if not hs[u].startswith("ERR")]
for cid, portal in PORTAL.items():
    r = {"portal": portal}
    try:
        res = {}
        for u in urls[:2]:
            f = "0x" + call(u, portal, "0xf2b4e617", blk)[-40:]
            cnt = int(call(u, f, "0x4d1975b4", blk), 16)
            res[u] = (f, cnt)
        r["factoryByEndpoint"] = res
        u = urls[0]; f, cnt = res[u]
        games = []
        for i in range(cnt - 1, max(cnt - 13, -1), -1):
            g = call(u, f, "0xbb8aa1fc" + hex(i)[2:].rjust(64, "0"), blk)
            gt, ts, px = int(g[2:66], 16), int(g[66:130], 16), "0x" + g[-40:]
            e = {"index": i, "gameType": gt, "createdAt": ts, "proxy": px}
            e["rootClaim"] = call(u, px, "0xbcef3b55", blk)
            for nm, sel in [("l2SequenceNumber", "0x99735e32"), ("l2BlockNumber", "0x8b85902b"), ("status", "0x200d2ed2")]:
                try: e[nm] = int(call(u, px, sel, blk), 16)
                except Exception as ex: e[nm] = "ERR " + str(ex)[:60]
            if len(urls) > 1:
                try: e["rootClaimSecondEndpoint"] = call(urls[1], px, "0xbcef3b55", blk)
                except Exception as ex: e["rootClaimSecondEndpoint"] = "ERR " + str(ex)[:60]
            games.append(e)
        r["games"] = games
        print(cid, f, cnt, [(g["index"], g["gameType"], g.get("l2SequenceNumber"), g.get("l2BlockNumber"), g["status"], g["rootClaim"][:12]) for g in games[:6]])
    except Exception as ex:
        r["error"] = str(ex)[:300]; print(cid, "ERR", r["error"])
    out[str(cid)] = r
out["refusals"] = REFUSALS
save("l1_games.json", out)
