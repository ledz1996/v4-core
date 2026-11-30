"""Avalanche: show that each replayed block is an ancestor of the header that settles it. Fetch the headers between the
last block of the range and the settling header, recompute every hash from the header fields and follow parentHash from
the settling header down to the first block of the range."""
import json, os, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import verify, txroot
cid = 43114; out = {"ranges": 0, "linked": 0, "headersFetched": 0, "bad": []}
for p in sorted(glob.glob(os.path.join(HERE, "raw", "43114", "*.json"))):
    cap = json.load(open(p)); out["ranges"] += 1
    top = cap["post"]["header"]; b = int(top["number"], 16)
    hs = {int(x["block"]["number"], 16): x["block"] for x in cap["blocks"]}
    need = [n for n in range(cap["end"] + 1, b) if n not in hs]
    got = txroot.batch(["https://avalanche-c-chain-rpc.publicnode.com", "https://api.avax.network/ext/bc/C/rpc"], [("eth_getBlockByNumber", [hex(n), False]) for n in need]) if need else []
    out["headersFetched"] += len(need)
    for n, h in zip(need, got): hs[n] = h
    hs[b] = top; ok = True
    for n in range(b, cap["start"] + 1, -1):
        h = hs.get(n); par = hs.get(n - 1)
        if not h or not par or not verify.header_hash(h, cid) or not verify.header_hash(par, cid) or h["parentHash"] != par["hash"]: ok = False; break
    out["linked"] += ok
    if not ok: out["bad"].append(os.path.relpath(p, HERE))
json.dump(out, open(os.path.join(HERE, "out", "chainlink_43114.json"), "w"), indent=1); print(json.dumps(out)[:400])
