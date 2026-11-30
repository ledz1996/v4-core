"""After the captures: is every header that carried a root used here still the canonical block at its height
on another provider, and at or below that provider's finalized block?"""
import json, glob, os, time
from vlib import rpc
SEC = {56: ["https://bsc-dataseed1.bnbchain.org", "https://bsc.blockrazor.xyz"], 137: ["https://polygon-bor-rpc.publicnode.com", "https://polygon.gateway.tenderly.co"],
       43114: ["https://avalanche-c-chain-rpc.publicnode.com", "https://api.avax.network/ext/bc/C/rpc"]}
out = {}
for cid in (56, 137, 43114):
    hs = {}
    for f in glob.glob(f"out/{cid}-*.json"):
        for r in json.load(open(f)):
            if r.get("ok"):
                for k in ("headerPre", "headerPost"): hs[r[k]["number"]] = (r[k]["hash"], r[k]["stateRoot"])
    fin = None
    for u in SEC[cid]:
        try: fin = int(rpc(u, "eth_getBlockByNumber", ["finalized", False])["number"], 16); finu = u; break
        except Exception as e: err = str(e)[:80]
    same = diff = fail = 0; diffs = []
    for n, (h, sr) in sorted(hs.items()):
        got = None
        for u in SEC[cid]:
            try: got = rpc(u, "eth_getBlockByNumber", [hex(n), False], retries=1); break
            except Exception: time.sleep(0.5)
        if got is None: fail += 1
        elif got["hash"] == h and got["stateRoot"] == sr: same += 1
        else: diff += 1; diffs.append(n)
    out[cid] = dict(headers=len(hs), stillCanonicalWithSameRoot=same, different=diff, unanswered=fail, differentAt=diffs, finalizedBlock=fin, finalizedFrom=finu if fin else None,
                    atOrBelowFinalized=sum(1 for n in hs if fin and n <= fin), first=min(hs), last=max(hs), checkedAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    print(cid, json.dumps(out[cid]), flush=True)
json.dump(out, open("out/canonical.json", "w"), indent=1)
