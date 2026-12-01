import sys, json, os
sys.path.insert(0, os.path.dirname(__file__))
from lib import rpc
url = sys.argv[1]; span = int(sys.argv[2]); step = int(sys.argv[3])
head = int(rpc(url, "eth_blockNumber", [])["result"], 16)
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
got = []
for lo in range(head - span, head, step):
    r = rpc(url, "eth_getLogs", [{"address": "0x0000000000000000000000000000000000001010", "topics": [T], "fromBlock": hex(lo), "toBlock": hex(min(lo + step - 1, head))}])
    if "result" not in r: print("refused", lo, r); break
    got += r["result"]
    if len(got) >= 5: break
json.dump(got, open("raw/polygon_face_transfer_logs.json", "w"), indent=1)
print(len(got))
for l in got[:8]: print(int(l["blockNumber"], 16), l["transactionHash"], l["topics"][1][-40:], l["topics"][2][-40:], int(l["data"], 16))
