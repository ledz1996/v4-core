"""R2, second form: pinned reads on replicas and bracketed reads on head-only hosts.
A head-only host (it answers every block tag with head state) is read between two of its own head numbers a and b.
The replica is then read at a and at b. The host is compared only when the replica words at a and b are equal,
so the comparison does not depend on logs and covers writers that emit none.
usage: r2_run.py <out.json>"""
import sys, json, time, hashlib
from vrpc import *
from slots import build, w
from r2_read import read_all
d = json.load(open("out/pm_logs.json")); pin0 = d["pin"]; logs = d["logs"]
P = int(call("hyperlend", "eth_blockNumber", []), 16) - 5
extra = {}
for h in ("hyperlend", "purroof"):
    extra[h] = call(h, "eth_getLogs", [{"address": PM, "fromBlock": hex(pin0 + 1), "toBlock": hex(P)}])
key = lambda l: (l["blockNumber"], l["logIndex"], l["transactionHash"], tuple(l["topics"]), l["data"])
assert [key(l) for l in extra["hyperlend"]] == [key(l) for l in extra["purroof"]]
logs = logs + extra["hyperlend"]
hdr = call("hyperlend", "eth_getBlockByNumber", [hex(P), False])
json.dump({"pin": P, "pinHash": hdr["hash"], "logs": logs}, open("out/pm_logs_r2.json", "w"))
slots, model = build(logs); slist = sorted(slots)
res = {"pin": P, "pinHash": hdr["hash"], "nLogs": len(logs), "nSlots": len(slist), "pinned": {}, "bracketed": {}}
ref = read_all("hyperlend", slist, hex(P))
for h in ("purroof", "drpc"):
    try:
        v = read_all(h, slist, hex(P))
        res["pinned"][h] = {"client": call(h, "web3_clientVersion", []), "diffs": [(hex(slist[i]), hex(ref[i]), hex(v[i])) for i in range(len(slist)) if v[i] != ref[i]]}
    except Exception as e: res["pinned"][h] = {"error": str(e)[:200]}
    print(h, res["pinned"][h].get("error") or len(res["pinned"][h]["diffs"]), file=sys.stderr)
res["pinned"]["hyperlend"] = {"client": call("hyperlend", "web3_clientVersion", []), "role": "reference side"}
for h in ("official", "hypurr", "thirdweb"):
    att = []
    for attempt in range(4):
        try:
            a = int(call(h, "eth_blockNumber", []), 16); v = read_all(h, slist, "latest"); b = int(call(h, "eth_blockNumber", []), 16)
            while int(call("hyperlend", "eth_blockNumber", []), 16) < b: time.sleep(1)
            Ra = read_all("hyperlend", slist, hex(a)); Rb = read_all("hyperlend", slist, hex(b))
            rec = {"a": a, "b": b, "replicaStable": Ra == Rb}
            if Ra == Rb:
                rec["diffs"] = [(hex(slist[i]), hex(Ra[i]), hex(v[i])) for i in range(len(slist)) if v[i] != Ra[i]]
                rec["nonzero"] = sum(1 for x in v if x)
            att.append(rec)
            if Ra == Rb: break
        except Exception as e:
            att.append({"error": str(e)[:200]}); time.sleep(5)
    res["bracketed"][h] = {"client": None, "attempts": att}
    try: res["bracketed"][h]["client"] = call(h, "web3_clientVersion", [])
    except Exception as e: pass
    print(h, att, file=sys.stderr)
from collections import Counter
res["nonzero"] = sum(1 for v in ref if v)
res["nonzeroByKind"] = dict(Counter(slots[slist[i]][0] for i in range(len(slist)) if ref[i]))
res["words"] = {hex(slist[i]): hex(ref[i]) for i in range(len(slist))}
res["wordsSha256"] = hashlib.sha256(json.dumps(res["words"], sort_keys=True).encode()).hexdigest()
json.dump(res, open(sys.argv[1], "w"))
print(json.dumps({k: v for k, v in res.items() if k != "words"}, indent=1))
