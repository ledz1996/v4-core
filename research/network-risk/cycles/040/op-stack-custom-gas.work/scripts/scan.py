"""Scan a block range on Celo for transactions that touch the PoolManager: every log the PoolManager emits, and every
Transfer log of a fee token (directory token or adapted token) that names the PoolManager. Then fetch each transaction
and keep those of type 0x7b. Usage: scan.py <from> <to> <out.json>"""
import sys, json, concurrent.futures as cf; sys.path.insert(0, "scripts")
from lib import *
U = "https://forno.celo.org"; PM = "0x288dc841a52fca2707c6947b3a777c5e56cd87bc"
TR = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
fcd = json.load(open("out/fcd.json")); toks = sorted({r["token"] for r in fcd["currencies"]})
a, b, outp = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
pad = "0x" + "0" * 24 + PM[2:]
def chunk(lo):
    hi = min(lo + 4999, b); fr, to = hex(lo), hex(hi); res = []
    res += rpc(U, "eth_getLogs", [{"address": PM, "fromBlock": fr, "toBlock": to}])
    res += rpc(U, "eth_getLogs", [{"address": toks, "topics": [TR, pad], "fromBlock": fr, "toBlock": to}])
    res += rpc(U, "eth_getLogs", [{"address": toks, "topics": [TR, None, pad], "fromBlock": fr, "toBlock": to}])
    return res
c0 = rpc(U, "web3_clientVersion", [])
logs = []
with cf.ThreadPoolExecutor(6) as ex:
    for r in ex.map(chunk, range(a, b + 1, 5000)): logs += r
txs = {}
for l in logs:
    t = txs.setdefault(l["transactionHash"], {"block": q(l["blockNumber"]), "index": q(l["transactionIndex"]), "pmLogs": 0, "feeTokenTransfers": {}})
    if l["address"].lower() == PM: t["pmLogs"] += 1
    else: t["feeTokenTransfers"][l["address"].lower()] = t["feeTokenTransfers"].get(l["address"].lower(), 0) + 1
def gettx(hh):
    x = rpc(U, "eth_getTransactionByHash", [hh], accept_null=False)
    return hh, x["type"], x.get("feeCurrency"), x["from"], x["to"]
with cf.ThreadPoolExecutor(8) as ex:
    for hh, ty, fc, fr, to in ex.map(gettx, list(txs)):
        txs[hh].update(type=ty, feeCurrency=fc, sender=fr, to=to)
c1 = rpc(U, "web3_clientVersion", [])
types = {}
for t in txs.values(): types[t["type"]] = types.get(t["type"], 0) + 1
out = {"endpoint": U, "clientBefore": c0, "clientAfter": c1, "from": a, "to": b, "logs": len(logs), "txCount": len(txs), "types": types,
       "cip64": {k: v for k, v in txs.items() if v["type"] == "0x7b"}, "all": txs}
json.dump(out, open(outp, "w"))
print(a, b, len(logs), len(txs), types, len(out["cip64"]))
