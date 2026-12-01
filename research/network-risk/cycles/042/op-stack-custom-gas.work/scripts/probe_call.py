#!/usr/bin/env python3
"""Run FaceProbe.run(face, target, amount) as an eth_call with a state override. Read only.
usage: probe_call.py RPC FACE TARGET AMOUNT_WEI [BLOCK]"""
import json, subprocess, sys, os
rpc, face, target, amount = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
block = sys.argv[5] if len(sys.argv) > 5 else "latest"
here = os.path.dirname(os.path.abspath(__file__))
art = json.load(open(os.path.join(here, "..", "probe", "out", "FaceProbe.sol", "FaceProbe.json")))
code = art["deployedBytecode"]["object"]
probe = "0x00000000000000000000000000000000c0ffee42"
sig = "run(address,address,uint256)"
data = subprocess.check_output(["cast", "calldata", sig, face, target, str(amount)]).decode().strip()
req = {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [
    {"from": "0x00000000000000000000000000000000000c0de1", "to": probe, "data": data, "gas": hex(5_000_000)},
    block,
    {probe: {"code": code, "balance": hex(10 * amount + 10)}}]}
out = subprocess.check_output(["curl", "-s", "-m", "60", "-X", "POST", "-H", "content-type: application/json", rpc, "-d", json.dumps(req)]).decode()
res = json.loads(out)
if "result" not in res:
    print(json.dumps(res)); sys.exit(1)
ty = "((uint256,uint256,bool,bool,uint256,bool,bytes,uint256,uint256,uint256,bool,uint256,uint256,uint256))"
dec = subprocess.check_output(["cast", "abi-decode", "--json", "f()" + ty, res["result"]]).decode()
vals = json.loads(dec)[0]
if isinstance(vals, str):
    print(vals); sys.exit(0)
names = ["nativeBefore", "faceBefore", "faceBalanceCallOk", "plainSendOk", "nativeAfterPlainSend", "faceTransferOk", "faceTransferRet", "nativeAfterFaceTransfer", "faceAfterFaceTransfer", "probeNativeAfterFaceTransfer", "faceTransferWithValueOk", "nativeAfterSelfdestruct", "faceAfterSelfdestruct", "targetCodeSize"]
print(json.dumps({"rpc": rpc, "block": block, "face": face, "target": target, "amount": amount, "probeStartBalance": 10 * amount + 10, "out": dict(zip(names, vals))}, indent=1))
