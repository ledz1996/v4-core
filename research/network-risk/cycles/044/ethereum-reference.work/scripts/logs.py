import sys, json
sys.path.insert(0, sys.argv[1])
from lib import *
out = sys.argv[2]
PMT = "0x000000000000000000000000000000000004444c5dc75cb358380d2e3de08a90"
TR = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
X = "0xf911a7ec46a2c6fa49193212fe4a2a9b95851c27"
START = 21688329  # PoolManager deployment block on Ethereum, checked below by eth_getCode at START-1 and START
END = 26534649
res = {}
def getlogs(ep, flt, name):
    try:
        r = rpc(ep, "eth_getLogs", [flt], timeout=120)
        print(name, ep, len(r)); return r
    except Exception as e:
        print(name, ep, "REFUSED", str(e)[:300]); return None
for ep in ("tenderly", "mevblocker", "blast", "tenderly2"):
    a = getlogs(ep, {"address": X, "fromBlock": hex(START), "toBlock": hex(END), "topics": [TR, None, PMT]}, "xamp_in")
    b = getlogs(ep, {"address": X, "fromBlock": hex(START), "toBlock": hex(END), "topics": [TR, PMT]}, "xamp_out")
    res[ep] = {"in": a, "out": b}
json.dump(res, open(f"{out}/xamp_pm_transfers_by_endpoint.json", "w"), indent=1)
