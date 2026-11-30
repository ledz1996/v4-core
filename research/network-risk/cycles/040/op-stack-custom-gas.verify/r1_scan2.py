"""R1 discovery, older range: PoolManager logs, then transaction types by batched lookups.
Usage: r1_scan2.py <logs rpc> <step> <types rpc> <from> <to> <out.json>"""
import sys, json, ssl, time, urllib.request, concurrent.futures as cf
import vlib as v
lurl, STEP, turl, lo, hi, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
PM = "0x288dc841a52fca2707c6947b3a777c5e56cd87bc"
def chunk(a):
    b = min(a + STEP - 1, hi)
    r = v.rpc(lurl, "eth_getLogs", [{"address": PM, "fromBlock": hex(a), "toBlock": hex(b)}], tries=8)
    return [(int(l["blockNumber"], 16), l["transactionHash"]) for l in r]
txs = {}; done = 0
with cf.ThreadPoolExecutor(5) as ex:
    for res in ex.map(chunk, range(lo, hi + 1, STEP)):
        for bn, h in res: txs[h] = bn
        done += 1
        if done % 500 == 0: print("log chunks", done, "txs", len(txs), flush=True)
print("pm txs", len(txs), "blocks", len(set(txs.values())), flush=True)
CTX = ssl.create_default_context()
def batch(hs):
    body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": "eth_getTransactionByHash", "params": [h]} for i, h in enumerate(hs)]).encode()
    for t in range(8):
        try:
            req = urllib.request.Request(turl, body, {"content-type": "application/json", "user-agent": "curl/8"})
            d = json.load(urllib.request.urlopen(req, timeout=60, context=CTX))
            if isinstance(d, list) and len(d) == len(hs) and all(x.get("result") for x in d):
                d.sort(key=lambda x: x["id"])
                assert all(x["result"]["hash"] == h for x, h in zip(d, hs))
                return [(h, x["result"]["type"], x["result"].get("feeCurrency")) for x, h in zip(d, hs)]
        except Exception as e: pass
        time.sleep(1.5 * (t + 1))
    raise RuntimeError("batch failed")
hl = sorted(txs, key=lambda h: txs[h]); res = {}; cnt = {}
with cf.ThreadPoolExecutor(4) as ex:
    for part in ex.map(batch, [hl[i:i + 100] for i in range(0, len(hl), 100)]):
        for h, t, fc in part:
            cnt[t] = cnt.get(t, 0) + 1
            if t == "0x7b": res[h] = {"block": txs[h], "type": t, "feeCurrency": fc}
print(cnt, flush=True)
json.dump({"logsRpc": lurl, "logsClient": v.rpc(lurl, "web3_clientVersion", []), "typesRpc": turl, "typesClient": v.rpc(turl, "web3_clientVersion", []),
           "from": lo, "to": hi, "pmTxs": len(txs), "firstPmTxBlock": min(txs.values()) if txs else None, "types": cnt, "feeCurrencyTxs": res}, open(out, "w"), indent=1)
