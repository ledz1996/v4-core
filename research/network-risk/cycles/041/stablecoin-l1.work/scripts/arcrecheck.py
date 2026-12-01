"""Later reread of the headers behind every closed Arc transition: the block must sit at or below the finalized tag of each
of the three providers and each must still serve the captured hash and state root for that number.
usage: arcrecheck.py <dir> [...] <out.json>"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcrpc import *
provs = {"official": OFFICIAL, "drpc": DRPC, "publicnode": PUBLICNODE}
fin = {k: int(rpc(u, "eth_getBlockByNumber", ["finalized", False])["number"], 16) for k, u in provs.items()}
ver = {k: rpc(u, "arc_getVersion", [])["cargo_version"] for k, u in provs.items()}; cv = {k: rpc(u, "web3_clientVersion", []) for k, u in provs.items()}
rows = []; bad = 0
for d in sys.argv[1:-1]:
    for l in open(os.path.join(d, "verdicts.jsonl")):
        r = json.loads(l)
        if not r.get("ok"): continue
        for side in ("preHeader", "postHeader"):
            n = r[side]["number"]; got = {}
            for k, u in provs.items():
                h = rpc(u, "eth_getBlockByNumber", [hex(n), False]); got[k] = (h["hash"], h["stateRoot"])
            ok = all(v == (r[side]["hash"], r[side]["stateRoot"]) for v in got.values()) and all(n <= f for f in fin.values())
            bad += not ok; rows.append({"file": r["file"], "side": side, "number": n, "hash": r[side]["hash"], "sameOnThree": ok})
json.dump({"t": time.time(), "finalized": fin, "arc_getVersion": ver, "web3_clientVersion": cv, "headersChecked": len(rows), "notSame": bad, "rows": rows}, open(sys.argv[-1], "w"), indent=0)
print(json.dumps({"finalized": fin, "versions": ver, "clients": cv, "headersChecked": len(rows), "notSame": bad}))
