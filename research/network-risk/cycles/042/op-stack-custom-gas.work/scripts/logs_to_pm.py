#!/usr/bin/env python3
"""List CELO token Transfer logs whose recipient is the PoolManager. usage: logs_to_pm.py RPC HI_BLOCK SPAN OUT"""
import json, subprocess, sys
rpc, hi, span, outp = sys.argv[1], int(sys.argv[2], 0), int(sys.argv[3]), sys.argv[4]
allr = []
lo = hi - span
b = hi
while b > lo:
    a = max(lo, b - 4999)
    q = {"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs", "params": [{"address": "0x471EcE3750Da237f93B8E339c536989b8978a438", "fromBlock": hex(a), "toBlock": hex(b), "topics": ["0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef", None, "0x000000000000000000000000288dc841a52fca2707c6947b3a777c5e56cd87bc"]}]}
    r = json.loads(subprocess.check_output(["curl", "-s", "-m", "60", "-X", "POST", "-H", "content-type: application/json", rpc, "-d", json.dumps(q)]).decode())
    if "result" not in r:
        print("error", r, file=sys.stderr); break
    allr = r["result"] + allr
    b = a - 1
json.dump(allr, open(outp, "w"))
print(len(allr))
for l in allr[-10:]:
    print(int(l["blockNumber"], 16), l["transactionHash"], l["topics"][1][-40:], int(l["data"], 16), l["logIndex"])
