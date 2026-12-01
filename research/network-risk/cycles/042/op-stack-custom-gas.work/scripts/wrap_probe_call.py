#!/usr/bin/env python3
"""Run WrapProbe.run(wrapped, target, amount) as an eth_call with a state override. Read only.
usage: wrap_probe_call.py RPC WRAPPED TARGET AMOUNT_WEI BLOCK"""
import json, subprocess, sys, os
rpc, wrapped, target, amount, block = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
here = os.path.dirname(os.path.abspath(__file__))
code = json.load(open(os.path.join(here, "..", "probe", "out", "WrapProbe.sol", "WrapProbe.json")))["deployedBytecode"]["object"]
probe = "0x00000000000000000000000000000000c0ffee43"
data = subprocess.check_output(["cast", "calldata", "run(address,address,uint256)", wrapped, target, str(amount)]).decode().strip()
req = {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"from": "0x00000000000000000000000000000000000c0de1", "to": probe, "data": data, "gas": hex(3_000_000)}, block, {probe: {"code": code, "balance": hex(10 * amount)}}]}
res = json.loads(subprocess.check_output(["curl", "-s", "-m", "60", "-X", "POST", "-H", "content-type: application/json", rpc, "-d", json.dumps(req)]).decode())
if "result" not in res: print(json.dumps(res)); sys.exit(1)
r = res["result"][2:]; w = [int(r[i:i+64], 16) for i in range(0, len(r), 64)]
names = ["nativeBefore", "wrappedBefore", "depositOk", "transferOk", "nativeAfter", "wrappedAfter", "wrapperNativeBefore", "wrapperNativeAfter"]
print(json.dumps({"rpc": rpc, "block": block, "wrapped": wrapped, "target": target, "amount": amount, "out": {n: str(v) for n, v in zip(names, w)}}))
