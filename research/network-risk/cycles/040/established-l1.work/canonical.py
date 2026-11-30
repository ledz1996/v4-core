"""After the captures: check that every header a transition was anchored to is still the canonical block at its height
and lies at or below the block the endpoint reports as finalized."""
import json, os, sys, glob, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import txroot
URL = {56: ["https://bsc-dataseed1.bnbchain.org", "https://bsc-rpc.publicnode.com"], 137: ["https://polygon-bor-rpc.publicnode.com", "https://rpc-mainnet.matic.quiknode.pro"],
       43114: ["https://api.avax.network/ext/bc/C/rpc", "https://avalanche-c-chain-rpc.publicnode.com"]}
out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
for cid in (137, 56, 43114):
    want = {}
    for p in glob.glob(os.path.join(HERE, "raw", str(cid), "*.json")):
        cap = json.load(open(p))
        for tag in ("pre", "post"): want[int(cap[tag]["header"]["number"], 16)] = cap[tag]["header"]["hash"]
    fin = int(txroot.batch(URL[cid], [("eth_getBlockByNumber", ["finalized", False])])[0]["number"], 16)
    nums = sorted(want); same = 0
    for i in range(0, len(nums), 50):
        got = txroot.batch(URL[cid], [("eth_getBlockByNumber", [hex(n), False]) for n in nums[i:i + 50]])
        same += sum(1 for n, g in zip(nums[i:i + 50], got) if g and g["hash"] == want[n])
    out[str(cid)] = {"rpc": URL[cid][0], "headers": len(nums), "stillCanonical": same, "finalizedBlock": fin, "atOrBelowFinalized": sum(1 for n in nums if n <= fin)}
json.dump(out, open(os.path.join(HERE, "out", "canonical.json"), "w"), indent=1); print(json.dumps(out))
