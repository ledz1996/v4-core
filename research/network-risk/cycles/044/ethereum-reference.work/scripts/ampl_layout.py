import sys, json
sys.path.insert(0, sys.argv[1])
from lib import *
out = sys.argv[2]
A = "0xd46ba6d942050d489dbd938a2c909a5d5039a161"; PM = "000000000004444c5dc75cb358380d2e3de08a90"
def call(to, sig, blk="finalized", ep="publicnode"):
    return rpc(ep, "eth_call", [{"to": to, "data": "0x" + keccak(sig.encode())[:4].hex()}, blk])
fin = rpc("publicnode", "eth_getBlockByNumber", ["finalized", False]); n = fin["number"]
supply = int(call(A, "totalSupply()", n), 16)
bal = int(rpc("publicnode", "eth_call", [{"to": A, "data": "0x70a08231" + "0" * 24 + PM}, n]), 16)
policy = "0x" + call(A, "monetaryPolicy()", n)[26:]
orch = "0x" + call(policy, "orchestrator()", n)[26:]
print("block", int(n, 16), "supply", supply, "balanceOf(PM)", bal, "monetaryPolicy", policy, "orchestrator", orch)
TOTAL_GONS = (2**256 - 1) - ((2**256 - 1) % (50 * 10**6 * 10**9))
gpf = TOTAL_GONS // supply
found = {}
for s in range(0, 260):
    v = int(rpc("publicnode", "eth_getStorageAt", [A, hex(s), n]), 16)
    if v == gpf: found["gonsPerFragment"] = s
    if v == supply: found["totalSupply"] = s
    if v and v == int(policy, 16): found["monetaryPolicy"] = s
for s in range(0, 260):
    k = "0x" + keccak(bytes(12) + bytes.fromhex(PM) + s.to_bytes(32, "big")).hex()
    v = int(rpc("publicnode", "eth_getStorageAt", [A, k, n]), 16)
    if v:
        found["gonBalances"] = s; found["gonBalancePM"] = str(v); found["gonBalanceSlotPM"] = k
        print("mapping slot", s, "gons", v, "-> balance", v // gpf)
        break
impl = rpc("publicnode", "eth_getStorageAt", [A, "0x7050c9e0f4ca769c69bd3a8ef740bc37934f8e2c036e5a723fd8ee048ed3f8c3", n])
found.update({"policy": policy, "orchestrator": orch, "implementationSlotZos": impl, "block": int(n, 16), "supply": supply, "balancePM": bal})
for name, a in (("ampl_policy", policy), ("ampl_orchestrator", orch), ("ampl_impl", "0x" + impl[26:])):
    c = rpc("publicnode", "eth_getCode", [a, n]); open(f"{out}/code_{name}.hex", "w").write(c)
    print(name, a, (len(c) - 2) // 2, "bytes", "keccak", keccak(h2b(c)).hex())
    found[name + "_codehash"] = "0x" + keccak(h2b(c)).hex()
print(found); json.dump(found, open(f"{out}/ampl_layout.json", "w"), indent=1)
