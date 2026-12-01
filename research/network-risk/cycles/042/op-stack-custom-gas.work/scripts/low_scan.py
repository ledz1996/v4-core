#!/usr/bin/env python3
"""Call balanceOf(target) on addresses 0x01..0x1ff and report any 32 byte answer equal to the native balance of target.
usage: low_scan.py RPC BLOCK TARGET OUT"""
import json, subprocess, sys
rpc, block, target, outp = sys.argv[1:5]
def post(body):
    return json.loads(subprocess.check_output(["curl", "-s", "-m", "60", "-X", "POST", "-H", "content-type: application/json", rpc, "-d", json.dumps(body)]).decode())
native = int(post({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [target, block]})["result"], 16)
data = "0x70a08231" + "0" * 24 + target[2:].lower()
ans = {}
ids = list(range(1, 0x200))
for i in range(0, len(ids), 10):
    r = post([{"jsonrpc": "2.0", "id": j, "method": "eth_call", "params": [{"to": "0x%040x" % j, "data": data}, block]} for j in ids[i:i+10]])
    if isinstance(r, dict): raise SystemExit(r)
    for x in r: ans[x["id"]] = x.get("result", "error")
match = [hex(j) for j, v in ans.items() if v not in ("error", "0x") and len(v) == 66 and int(v, 16) == native]
nonempty = {hex(j): v[:74] for j, v in sorted(ans.items()) if v not in ("error", "0x")}
json.dump({"rpc": rpc, "block": block, "target": target, "nativeBalanceWei": str(native), "addressesScanned": "0x01..0x1ff", "answersEqualToNativeBalance": match, "nonEmptyAnswers": nonempty}, open(outp, "w"), indent=1)
print("native", native, "equal:", match, "non-empty answers at:", list(nonempty.keys()))
