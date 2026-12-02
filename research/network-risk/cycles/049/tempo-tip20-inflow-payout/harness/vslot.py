import sys, subprocess
sys.path.insert(0, sys.argv[1])
from rpc import rpc
REG = "0xfdc0000000000000000000000000000000000000"
MID = "c0049abc"
V = "0x" + MID + "fd" * 10 + "000000000001"
MASTER = "00000000000000000000000000000000c0049e01"
def k(key32):
    return subprocess.check_output(["cast", "keccak", "0x" + key32 + "0" * 64], text=True).strip()
keys = {"left": MID + "0" * 56, "right": "0" * 56 + MID}
vals = {"low": "0" * 24 + MASTER, "high": MASTER + "0" * 24}
data = "0x" + subprocess.check_output(["cast", "calldata", "resolveRecipient(address)", V], text=True).strip()[2:]
for kn, kv in keys.items():
    for vn, vv in vals.items():
        ov = {REG: {"stateDiff": {k(kv): "0x" + vv}}}
        r = rpc("eth_call", [{"to": REG, "data": data}, "latest", ov])
        print(kn, vn, r)
