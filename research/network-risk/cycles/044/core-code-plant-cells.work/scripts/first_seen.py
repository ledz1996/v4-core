import sys, json
sys.path.insert(0, sys.argv[1])
from rpc import call
URL = "https://gateway.tenderly.co/public/mainnet"
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
pad = "0x" + "0" * 24 + PM[2:]
tok = sys.argv[2]
r = call(URL, "eth_getLogs", [{"address": tok, "topics": [T, None, pad], "fromBlock": hex(21000000), "toBlock": hex(int(sys.argv[3]))}], 90)
if "result" in r:
    L = r["result"]; print("transfers in:", len(L), "first block", int(L[0]["blockNumber"],16) if L else None, "last", int(L[-1]["blockNumber"],16) if L else None)
else: print(json.dumps(r)[:400])
r = call(URL, "eth_getLogs", [{"address": tok, "topics": [T, pad], "fromBlock": hex(21000000), "toBlock": hex(int(sys.argv[3]))}], 90)
if "result" in r:
    L = r["result"]; print("transfers out:", len(L), "first block", int(L[0]["blockNumber"],16) if L else None, "last", int(L[-1]["blockNumber"],16) if L else None)
else: print(json.dumps(r)[:400])
