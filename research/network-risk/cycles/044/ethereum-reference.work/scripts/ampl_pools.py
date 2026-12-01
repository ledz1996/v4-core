import sys, json
sys.path.insert(0, sys.argv[1])
from lib import *
out = sys.argv[2]
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"
A = "0x000000000000000000000000d46ba6d942050d489dbd938a2c909a5d5039a161"
X = "0x000000000000000000000000f911a7ec46a2c6fa49193212fe4a2a9b95851c27"
INIT = "0x" + keccak(b"Initialize(bytes32,address,address,uint24,int24,address,uint160,int24)").hex()
ML = "0x" + keccak(b"ModifyLiquidity(bytes32,address,int24,int24,int256,bytes32)").hex()
SW = "0x" + keccak(b"Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)").hex()
DN = "0x" + keccak(b"Donate(bytes32,address,uint256,uint256)").hex()
T6909 = "0x" + keccak(b"Transfer(address,address,address,uint256,uint256)").hex()
START = 21688329; END = int(rpc("publicnode", "eth_getBlockByNumber", ["finalized", False])["number"], 16)
res = {"start": START, "end": END, "topics": {"Initialize": INIT, "ModifyLiquidity": ML, "Swap": SW, "Donate": DN, "Transfer6909": T6909}}
def gl(topics, name, frm=START, to=END):
    outl = {}
    for ep in ("tenderly", "tenderly2"):
        try: outl[ep] = rpc(ep, "eth_getLogs", [{"address": PM, "fromBlock": hex(frm), "toBlock": hex(to), "topics": topics}], timeout=120)
        except Exception as e: outl[ep] = None; print(name, ep, "REFUSED", str(e)[:200])
    ok = [v for v in outl.values() if v is not None]
    print(name, [len(v) for v in ok], "equal", all(v == ok[0] for v in ok))
    return ok[0]
res["init_ampl0"] = gl([INIT, None, A], "init currency0=AMPL")
res["init_ampl1"] = gl([INIT, None, None, A], "init currency1=AMPL")
res["init_xamp0"] = gl([INIT, None, X], "init currency0=XAMP")
res["init_xamp1"] = gl([INIT, None, None, X], "init currency1=XAMP")
res["claims_ampl"] = gl([T6909, None, None, A], "6909 transfers id=AMPL")
res["claims_xamp"] = gl([T6909, None, None, X], "6909 transfers id=XAMP")
ids = [l["topics"][1] for l in res["init_ampl0"] + res["init_ampl1"]]
xids = [l["topics"][1] for l in res["init_xamp0"] + res["init_xamp1"]]
res["ampl_pool_ids"] = ids; res["xamp_pool_ids"] = xids
def chunks(a, n):
    for i in range(0, len(a), n): yield a[i:i+n]
for nm, idl in (("ampl", ids), ("xamp", xids)):
    for ev, t in (("modify", ML), ("swap", SW), ("donate", DN)):
        acc = []
        for c in chunks(idl, 50): acc += gl([t, c], f"{nm} {ev} ({len(c)} pools)")
        res[f"{nm}_{ev}"] = acc
json.dump(res, open(f"{out}/pm_pool_logs.json", "w"))
print({k: len(v) for k, v in res.items() if isinstance(v, list)})
