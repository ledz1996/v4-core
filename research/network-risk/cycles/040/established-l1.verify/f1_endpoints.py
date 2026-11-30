"""Finding 1 fact check: what BNB Chain endpoints answer to eth_getProof for the PoolManager and slot 0.
Read-only. Writes raw/findings/bsc_getproof_endpoints.json."""
import json, time
from vlib import rpc
PM = "0x28e2ea090877bf75740558f6bfb36a5ffee9e9df"
EPS = ["https://bsc.blockrazor.xyz", "https://rpc-bsc.48.club", "https://bsc.rpc.blxrbdn.com", "https://bsc.drpc.org", "https://bsc.api.pocket.network",
       "https://bsc-mainnet.nodereal.io/v1/64a9df0874fb4a93b9d0a3849de012d3", "https://public-bsc.nownodes.io", "https://bsc-rpc.publicnode.com", "https://bsc-dataseed1.bnbchain.org"]
out = {"_readAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
for u in EPS:
    r = {}
    for name, meth, params in (("cv", "web3_clientVersion", []), ("proof", "eth_getProof", [PM, ["0x0"], "latest"]), ("slot0", "eth_getStorageAt", [PM, "0x0", "latest"])):
        try: r[name] = rpc(u, meth, params, timeout=12, retries=0)
        except Exception as e: r[name] = "ERR " + str(e)[:120]
    out[u] = r; p = r["proof"]
    if isinstance(p, dict):
        print(u, r["cv"], "| accountProof", None if p.get("accountProof") is None else len(p["accountProof"]), "storageHash", p.get("storageHash", "")[:14],
              "value", p["storageProof"][0]["value"], "nodes", len(p["storageProof"][0]["proof"]), "| getStorageAt", str(r["slot0"])[-40:])
    else: print(u, r["cv"], "|", p)
json.dump(out, open("raw/findings/bsc_getproof_endpoints.json", "w"), indent=1)
