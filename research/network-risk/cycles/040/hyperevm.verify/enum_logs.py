"""Enumerate every PoolManager log from the deployment block to a pin on two replicas and compare."""
import sys, json, hashlib
from vrpc import *
START = 45998366
pin = int(sys.argv[1]) if len(sys.argv) > 1 else int(call("hyperlend", "eth_blockNumber", []), 16) - 30
out = {}
for h in ("hyperlend", "purroof"):
    logs = []
    a = START
    while a <= pin:
        b = min(a + 99999, pin)
        r = call(h, "eth_getLogs", [{"address": PM, "fromBlock": hex(a), "toBlock": hex(b)}])
        logs += r; a = b + 1
    out[h] = logs
    print(h, len(logs), file=sys.stderr)
def norm(l): return (int(l["blockNumber"],16), int(l["transactionIndex"],16), int(l["logIndex"],16), l["blockHash"], l["transactionHash"], tuple(l["topics"]), l["data"])
A = [norm(l) for l in out["hyperlend"]]; B = [norm(l) for l in out["purroof"]]
strip = lambda x: [(n[0], n[4], n[5], n[6]) for n in x]
print("equal incl. indexes:", A == B, "equal on (block, tx, topics, data):", strip(A) == strip(B))
hdr = call("hyperlend", "eth_getBlockByNumber", [hex(pin), False])
json.dump({"pin": pin, "pinHash": hdr["hash"], "logs": out["hyperlend"]}, open("out/pm_logs.json", "w"))
print("pin", pin, hdr["hash"], "logs", len(A), "txs", len({n[4] for n in A}), "blocks", len({n[0] for n in A}))
from collections import Counter
print(Counter(n[5][0] for n in A).most_common())
