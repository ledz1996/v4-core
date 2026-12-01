"""A1, network half. For each of the 21 networks, look in recent blocks for a mined transaction in which the
PoolManager emitted Swap events for two different senders (topic 2). Two senders in one transaction are two
callers that share one transient storage. Read-only JSON-RPC, no keys. Raw answers go to raw/a1/.
Usage: python3 -I scripts/a1_two_callers.py <networks.json> <outdir>"""
import json, sys, urllib.request, time, os
TOPIC0 = "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f"
nets = json.load(open(sys.argv[1]))["networks"]; out = sys.argv[2]
def rpc(url, method, params):
    req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "research-client"})
    with urllib.request.urlopen(req, timeout=25) as r: return json.loads(r.read())
res = []
for n in nets:
    cid, url, pm = n["chainId"], n["rpc"], n["poolManager"]
    rec = {"chainId": cid, "name": n["name"], "rpc": url, "found": None, "error": None, "blocksScanned": 0, "swapLogs": 0}
    try:
        head = int(rpc(url, "eth_blockNumber", [])["result"], 16)
        step = 500; hi = head; tries = 0
        while tries < 24 and rec["found"] is None:
            lo = hi - step + 1
            a = rpc(url, "eth_getLogs", [{"address": pm, "topics": [TOPIC0], "fromBlock": hex(lo), "toBlock": hex(hi)}])
            tries += 1
            if "error" in a:
                rec["error"] = a["error"]
                if step > 10: step = max(10, step // 5); continue
                break
            logs = a["result"]; rec["blocksScanned"] += hi - lo + 1; rec["swapLogs"] += len(logs)
            by = {}
            for l in logs: by.setdefault(l["transactionHash"], set()).add(l["topics"][2])
            multi = [(h, sorted(s)) for h, s in by.items() if len(s) >= 2]
            if multi:
                h, s = multi[0]
                rc = rpc(url, "eth_getTransactionReceipt", [h])
                json.dump(rc, open(os.path.join(out, f"receipt_{cid}_{h}.json"), "w"))
                r = rc["result"]
                rec["found"] = {"tx": h, "block": int(r["blockNumber"], 16), "status": r["status"], "senders": ["0x" + x[-40:] for x in s],
                                "poolManagerSwapLogs": sum(1 for l in r["logs"] if l["address"].lower() == pm.lower() and l["topics"][0] == TOPIC0),
                                "txFrom": r["from"], "txTo": r["to"]}
                rec["error"] = None
            hi = lo - 1; time.sleep(0.2)
    except Exception as e:
        rec["error"] = repr(e)[:200]
    res.append(rec); print(json.dumps(rec), flush=True)
json.dump(res, open(os.path.join(out, "two_callers.json"), "w"), indent=1)
