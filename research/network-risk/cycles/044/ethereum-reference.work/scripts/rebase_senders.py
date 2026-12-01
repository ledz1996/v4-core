import sys, json, subprocess, collections
sys.path.insert(0, sys.argv[1])
from lib import *
out = sys.argv[2]
t = json.load(open(out + "/ampl_timeline.json"))
txs = [f["tx"] for f in t["falls"]]
res = {}
for i in range(0, len(txs), 25):
    body = json.dumps([{"jsonrpc": "2.0", "id": j, "method": "eth_getTransactionByHash", "params": [h]} for j, h in enumerate(txs[i:i+25])])
    p = subprocess.run(["curl", "-s", "-m", "60", "-X", "POST", "-H", "content-type: application/json", "--data", body, EP["publicnode"]], capture_output=True)
    d = json.loads(p.stdout)
    if isinstance(d, dict): print("batch refused", str(d)[:200]); break
    for x in d: res[x["result"]["hash"]] = {"from": x["result"]["from"], "to": x["result"]["to"], "selector": x["result"]["input"][:10], "block": int(x["result"]["blockNumber"], 16)}
c = collections.Counter((v["from"], v["to"], v["selector"]) for v in res.values())
print(len(res), "of", len(txs)); print(c)
json.dump({"gradeD": "eth_getTransactionByHash answers, no root check", "bySenderToSelector": [[list(k), n] for k, n in c.items()], "txs": res}, open(out + "/ampl_fall_senders.json", "w"), indent=1)
