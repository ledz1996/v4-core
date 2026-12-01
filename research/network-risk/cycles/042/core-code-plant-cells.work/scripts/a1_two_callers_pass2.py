"""A1, network half, second pass for the networks where the first pass found no transaction or the endpoint refused.
Smaller block ranges, deeper window, pauses between requests. Read-only JSON-RPC, no keys.
Usage: python3 -I scripts/a1_two_callers_pass2.py <networks.json> <first pass two_callers.json> <outdir>"""
import json, sys, urllib.request, time, os
TOPIC0 = "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f"
nets = {n["chainId"]: n for n in json.load(open(sys.argv[1]))["networks"]}
first = json.load(open(sys.argv[2])); out = sys.argv[3]
def rpc(url, method, params):
    req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "research-client"})
    with urllib.request.urlopen(req, timeout=25) as r: return json.loads(r.read())
res = []
for f in first:
    if f["found"]: continue
    n = nets[f["chainId"]]; cid, url, pm = n["chainId"], n["rpc"], n["poolManager"]
    rec = {"chainId": cid, "name": n["name"], "rpc": url, "found": None, "error": None, "blocksScanned": 0, "swapLogs": 0}
    t0 = time.time()
    try:
        head = int(rpc(url, "eth_blockNumber", [])["result"], 16)
        step = 100; hi = head; fails = 0
        while time.time() - t0 < 100 and rec["found"] is None and fails < 6:
            lo = hi - step + 1
            try:
                a = rpc(url, "eth_getLogs", [{"address": pm, "topics": [TOPIC0], "fromBlock": hex(lo), "toBlock": hex(hi)}])
            except Exception as e:
                rec["error"] = repr(e)[:160]; fails += 1; time.sleep(3); continue
            if "error" in a:
                rec["error"] = a["error"]; fails += 1; step = max(5, step // 4); time.sleep(2); continue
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
            elif len(logs) < 50 and step < 2000: step *= 2
            hi = lo - 1; time.sleep(0.4)
    except Exception as e:
        rec["error"] = repr(e)[:200]
    res.append(rec); print(json.dumps(rec), flush=True)
json.dump(res, open(os.path.join(out, "two_callers_pass2.json"), "w"), indent=1)
