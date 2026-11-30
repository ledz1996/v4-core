"""R1 discovery: PoolManager logs on Celo from a provider other than forno.celo.org, then transaction types.
Usage: r1_scan.py <rpc> <from> <to> <out.json>"""
import sys, json, concurrent.futures as cf
import vlib as v
url, lo, hi, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
PM = "0x288dc841a52fca2707c6947b3a777c5e56cd87bc"
STEP = 1000
def chunk(a):
    b = min(a + STEP - 1, hi)
    r = v.rpc(url, "eth_getLogs", [{"address": PM, "fromBlock": hex(a), "toBlock": hex(b)}], tries=6)
    return [(int(l["blockNumber"], 16), l["transactionHash"]) for l in r]
txs = {}
with cf.ThreadPoolExecutor(6) as ex:
    for res in ex.map(chunk, range(lo, hi + 1, STEP)):
        for bn, h in res: txs[h] = bn
print("pm txs", len(txs), "blocks", len(set(txs.values())), flush=True)
def typ(h):
    t = v.rpc(url, "eth_getTransactionByHash", [h], tries=6)
    return h, t["type"], t.get("feeCurrency")
res = {}
with cf.ThreadPoolExecutor(8) as ex:
    for h, t, fc in ex.map(typ, list(txs)):
        res[h] = {"block": txs[h], "type": t, "feeCurrency": fc}
cnt = {}
for x in res.values(): cnt[x["type"]] = cnt.get(x["type"], 0) + 1
print(cnt)
json.dump({"rpc": url, "clientVersion": v.rpc(url, "web3_clientVersion", []), "from": lo, "to": hi, "pmTxs": len(res), "types": cnt,
           "feeCurrencyTxs": {h: x for h, x in res.items() if x["type"] == "0x7b"}}, open(out, "w"), indent=1)
