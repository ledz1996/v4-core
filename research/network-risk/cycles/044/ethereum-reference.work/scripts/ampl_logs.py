import sys, json
sys.path.insert(0, sys.argv[1])
from lib import *
out = sys.argv[2]
PMT = "0x000000000000000000000000000000000004444c5dc75cb358380d2e3de08a90"
TR = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
A = "0xd46ba6d942050d489dbd938a2c909a5d5039a161"; X = "0xf911a7ec46a2c6fa49193212fe4a2a9b95851c27"
LR = "0x" + keccak(b"LogRebase(uint256,uint256)").hex()
START = 21688329; END = int(rpc("publicnode", "eth_getBlockByNumber", ["finalized", False])["number"], 16)
res = {"start": START, "end": END, "logRebaseTopic": LR}
for ep in ("tenderly", "tenderly2"):
    r = {}
    r["ampl_in"] = rpc(ep, "eth_getLogs", [{"address": A, "fromBlock": hex(START), "toBlock": hex(END), "topics": [TR, None, PMT]}], timeout=120)
    r["ampl_out"] = rpc(ep, "eth_getLogs", [{"address": A, "fromBlock": hex(START), "toBlock": hex(END), "topics": [TR, PMT]}], timeout=120)
    r["ampl_rebase"] = rpc(ep, "eth_getLogs", [{"address": A, "fromBlock": hex(START), "toBlock": hex(END), "topics": [LR]}], timeout=120)
    r["xamp_rebase"] = rpc(ep, "eth_getLogs", [{"address": X, "fromBlock": hex(START), "toBlock": hex(END), "topics": [LR]}], timeout=120)
    r["xamp_in"] = rpc(ep, "eth_getLogs", [{"address": X, "fromBlock": hex(START), "toBlock": hex(END), "topics": [TR, None, PMT]}], timeout=120)
    r["xamp_out"] = rpc(ep, "eth_getLogs", [{"address": X, "fromBlock": hex(START), "toBlock": hex(END), "topics": [TR, PMT]}], timeout=120)
    r["rebaser_all"] = rpc(ep, "eth_getLogs", [{"address": "0x8ceb211a7567cf399e1ee01e6974bf4a13b64c04", "fromBlock": hex(START), "toBlock": hex(END)}], timeout=120)
    res[ep] = r
    print(ep, {k: len(v) for k, v in r.items()})
print("same on both", res["tenderly"] == res["tenderly2"])
json.dump(res, open(f"{out}/ampl_xamp_logs.json", "w"), indent=1)
r = res["tenderly"]
ev = [("in", l) for l in r["ampl_in"]] + [("out", l) for l in r["ampl_out"]]
ev.sort(key=lambda x: (int(x[1]["blockNumber"], 16), int(x[1]["logIndex"], 16)))
for k, l in ev: print(k, int(l["blockNumber"], 16), l["transactionHash"], int(l["data"], 16), "from", l["topics"][1][26:], "to", l["topics"][2][26:])
print("xamp rebase logs", [(int(l["blockNumber"], 16), l["transactionHash"], int(l["data"], 16)) for l in r["xamp_rebase"]])
print("rebaser logs", [(int(l["blockNumber"], 16), l["topics"][0][:10]) for l in r["rebaser_all"]])
print("ampl rebases", len(r["ampl_rebase"]), "first", int(r["ampl_rebase"][0]["blockNumber"], 16) if r["ampl_rebase"] else None)
