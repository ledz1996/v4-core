"""Balances of every pool currency at the PoolManager: official software at head, bracketed by replica reads at the two head numbers."""
import json, sys, time
from vrpc import *
from slots import w
rows = json.load(open("out/r3_solvency.json"))["rows"]; curs = [int(r["currency"], 16) for r in rows]
def bal(host, tag):
    out = []
    for i in range(0, len(curs), 20):
        part = curs[i:i + 20]
        reqs = [("eth_getBalance", [PM, tag]) if c == 0 else ("eth_call", [{"to": "0x%040x" % c, "data": "0x70a08231" + w(int(PM, 16)).hex()}, tag]) for c in part]
        out += [None if r == "0x" else int(r[:66], 16) for r in batch(host, reqs)]; time.sleep(0.3)
    return out
res = {}
for h in ("official", "hypurr"):
    for attempt in range(4):
        a = int(call(h, "eth_blockNumber", []), 16); v = bal(h, "latest"); b = int(call(h, "eth_blockNumber", []), 16)
        while int(call("hyperlend", "eth_blockNumber", []), 16) < b: time.sleep(1)
        Ra = bal("hyperlend", hex(a)); Rb = bal("hyperlend", hex(b))
        if Ra == Rb:
            res[h] = {"a": a, "b": b, "currencies": len(curs), "differing": [("0x%040x" % curs[i], str(Ra[i]), str(v[i])) for i in range(len(curs)) if v[i] != Ra[i]]}; break
        res[h] = {"a": a, "b": b, "replicaStable": False}
json.dump(res, open("out/r3_official_bal.json", "w")); print(json.dumps(res))
