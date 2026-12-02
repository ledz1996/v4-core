import sys, json, subprocess
sys.path.insert(0, sys.argv[1])
from rpc import rpc
TOK = "0x20c0000000000000000000000000000000000000"
H = sys.argv[2]
bal = rpc("eth_call", [{"to": TOK, "data": "0x70a08231" + H[2:].lower().rjust(64, "0")}, "latest"])
print("balanceOf", H, bal)
for i in range(0, 20):
    slot = subprocess.check_output(["cast", "index", "address", H, str(i)], text=True).strip()
    v = rpc("eth_getStorageAt", [TOK, slot, "latest"])
    print(i, slot, v.get("result"))
