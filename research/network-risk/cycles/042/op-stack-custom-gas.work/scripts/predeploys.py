#!/usr/bin/env python3
"""List code length, native balance and balanceOf(target) for the 0x4200..00 to 0x4200..ff range.
usage: predeploys.py RPC BLOCK TARGET OUT"""
import json, subprocess, sys, hashlib
rpc, block, target, outp = sys.argv[1:5]
def batch(reqs):
    out = []
    for i in range(0, len(reqs), 10):
        r = json.loads(subprocess.check_output(["curl", "-s", "-m", "60", "-X", "POST", "-H", "content-type: application/json", rpc, "-d", json.dumps(reqs[i:i+10])]).decode())
        if isinstance(r, dict): raise SystemExit(r)
        out += r
    return {x["id"]: x for x in out}
addrs = ["0x42000000000000000000000000000000000000%02x" % i for i in range(256)]
codes = batch([{"jsonrpc": "2.0", "id": i, "method": "eth_getCode", "params": [a, block]} for i, a in enumerate(addrs)])
rows = []
live = [i for i in range(256) if len(codes[i].get("result", "0x")) > 2]
bo = batch([{"jsonrpc": "2.0", "id": i, "method": "eth_call", "params": [{"to": addrs[i], "data": "0x70a08231" + "0" * 24 + target[2:].lower()}, block]} for i in live])
bal = batch([{"jsonrpc": "2.0", "id": i, "method": "eth_getBalance", "params": [addrs[i], block]} for i in live])
for i in live:
    c = bytes.fromhex(codes[i]["result"][2:])
    rows.append({"address": addrs[i], "codeLen": len(c), "codeSha256": hashlib.sha256(c).hexdigest()[:16], "nativeBalanceWei": str(int(bal[i]["result"], 16)), "balanceOfTarget": bo[i].get("result", "revert: " + json.dumps(bo[i].get("error")))[:140]})
json.dump({"rpc": rpc, "block": block, "target": target, "rows": rows}, open(outp, "w"), indent=1)
for r in rows: print(r["address"][-4:], r["codeLen"], r["codeSha256"], r["nativeBalanceWei"], r["balanceOfTarget"][:80])
