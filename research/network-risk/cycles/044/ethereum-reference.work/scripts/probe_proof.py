import sys, json
sys.path.insert(0, sys.argv[1])
from lib import *
X = "0xf911a7ec46a2c6fa49193212fe4a2a9b95851c27"
PM = "000000000004444c5dc75cb358380d2e3de08a90"
slot_bal = "0x" + keccak(bytes(12) + bytes.fromhex(PM) + (3).to_bytes(32, "big")).hex()
print("slot of _gonBalances[PoolManager]", slot_bal)
for ep in ("tenderly", "drpc", "mevblocker", "blast", "tenderly2", "publicnode"):
    try:
        r = rpc(ep, "eth_getProof", [X, ["0x1", "0x2", slot_bal], hex(26477497)], retries=1)
        print(ep, "ok", r["storageHash"], [(s["key"], s["value"]) for s in r["storageProof"]])
    except Exception as e:
        print(ep, "REFUSED", str(e)[:250])
