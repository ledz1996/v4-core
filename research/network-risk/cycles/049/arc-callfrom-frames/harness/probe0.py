import sys, json
sys.path.insert(0, sys.argv[1])
from rpc import rpc, set_log
set_log(sys.argv[2] + "/probe0.jsonl")
print(rpc("eth_chainId", []))
print(rpc("web3_clientVersion", []))
h = rpc("eth_getBlockByNumber", ["latest", False])["result"]
print({k: h[k] for k in ("number", "timestamp", "gasLimit", "baseFeePerGas")}, int(h["timestamp"], 16))
blk = h["number"]
for name, a in (("Memo", "0x5294E9927c3306DcBaDb03fe70b92e01cCede505"), ("Multicall3From", "0x522fAf9A91c41c443c66765030741e4AaCe147D0"), ("CallFrom", "0x1800000000000000000000000000000000000003")):
    c = rpc("eth_getCode", [a, blk])
    r = c.get("result", c)
    print(name, a, len(r)//2 - 1 if isinstance(r, str) else r)
    open(sys.argv[2] + "/code_%s.hex" % name, "w").write(r if isinstance(r, str) else json.dumps(r))
# direct call to CallFrom from an arbitrary address
data = "0x" + "9a2b8f1c"  # placeholder selector; real one computed later
print(rpc("eth_call", [{"from": "0x00000000000000000000000000000000000a11ce", "to": "0x1800000000000000000000000000000000000003", "data": data, "gas": hex(1000000)}, blk]))
