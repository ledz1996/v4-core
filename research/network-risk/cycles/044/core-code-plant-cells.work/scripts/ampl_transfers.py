"""Every AMPL Transfer log that names the Ethereum PoolManager, saved with counterparty and amount, and the totals.
Usage: python3 -I ampl_transfers.py <scriptsdir> <out.json>"""
import sys, json
sys.path.insert(0, sys.argv[1])
from rpc import call
URL = "https://gateway.tenderly.co/public/mainnet"
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"; TOKEN = "0xd46ba6d942050d489dbd938a2c909a5d5039a161"
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
pad = "0x" + "0" * 24 + PM[2:]
def logs(topics):
    r = call(URL, "eth_getLogs", [{"address": TOKEN, "topics": topics, "fromBlock": hex(21814540), "toBlock": hex(26534649)}], 120)
    return r["result"]
tin = logs([T, None, pad]); tout = logs([T, pad])
rows = [{"block": int(l["blockNumber"], 16), "ti": int(l["transactionIndex"], 16), "li": int(l["logIndex"], 16), "tx": l["transactionHash"], "dir": "in", "who": "0x" + l["topics"][1][26:], "amount": int(l["data"], 16)} for l in tin] + \
       [{"block": int(l["blockNumber"], 16), "ti": int(l["transactionIndex"], 16), "li": int(l["logIndex"], 16), "tx": l["transactionHash"], "dir": "out", "who": "0x" + l["topics"][2][26:], "amount": int(l["data"], 16)} for l in tout]
rows.sort(key=lambda r: (r["block"], r["li"]))
sin = sum(r["amount"] for r in rows if r["dir"] == "in"); sout = sum(r["amount"] for r in rows if r["dir"] == "out")
json.dump({"rows": rows, "sumIn": sin, "sumOut": sout}, open(sys.argv[2], "w"), indent=1)
print("in", len(tin), sin, "out", len(tout), sout, "net", sin - sout)
