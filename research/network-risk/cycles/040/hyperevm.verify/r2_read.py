"""R2: read every derived slot through eth_call extsload(bytes32[]) on several hosts and compare.
usage: r2_read.py <out.json>   (pin comes from out/pm_logs.json)"""
import sys, json, time, hashlib
from vrpc import *
from slots import build, w
SEL = "dbd035ff"
def enc(slist): return "0x" + SEL + w(32).hex() + w(len(slist)).hex() + "".join(w(s).hex() for s in slist)
def dec(res, n):
    b = bytes.fromhex(res[2:]); assert int.from_bytes(b[0:32], "big") == 32 and int.from_bytes(b[32:64], "big") == n and len(b) == 64 + 32 * n
    return [int.from_bytes(b[64 + 32 * i: 96 + 32 * i], "big") for i in range(n)]
def read_all(host, slist, tag, chunk=150):
    out = []
    for i in range(0, len(slist), chunk):
        part = slist[i:i + chunk]
        r = call(host, "eth_call", [{"to": PM, "data": enc(part)}, tag])
        out += dec(r, len(part)); time.sleep(0.15)
    return out
if __name__ == "__main__":
    d = json.load(open("out/pm_logs.json")); pin = d["pin"]
    slots, model = build(d["logs"]); slist = sorted(slots)
    res = {"pin": pin, "pinHash": d["pinHash"], "nSlots": len(slist), "hosts": {}}
    heads0 = {h: int(call(h, "eth_blockNumber", []), 16) for h in ("official", "hypurr", "thirdweb", "hyperlend", "purroof", "drpc")}
    vals = {}
    plan = [("hyperlend", hex(pin)), ("purroof", hex(pin)), ("drpc", hex(pin)), ("official", "latest"), ("thirdweb", "latest"), ("hypurr", "latest")]
    for h, tag in plan:
        try:
            a = int(call(h, "eth_blockNumber", []), 16); vals[h] = read_all(h, slist, tag); b = int(call(h, "eth_blockNumber", []), 16)
            res["hosts"][h] = {"tag": tag, "headBefore": a, "headAfter": b, "client": call(h, "web3_clientVersion", [])}
            print(h, tag, a, b, "nonzero", sum(1 for v in vals[h] if v), file=sys.stderr)
        except Exception as e:
            res["hosts"][h] = {"error": str(e)[:300]}; print(h, "ERR", e, file=sys.stderr)
    top = max(v["headAfter"] for v in res["hosts"].values() if "headAfter" in v)
    # quiet interval: no PoolManager log after the pin up to the highest head seen, on both replicas; and replica words at `top` equal those at the pin
    quiet = {}
    for h in ("hyperlend", "purroof"):
        quiet[h] = len(call(h, "eth_getLogs", [{"address": PM, "fromBlock": hex(pin + 1), "toBlock": hex(top)}]))
    vals["hyperlend@top"] = read_all("hyperlend", slist, hex(top))
    res["quiet"] = {"from": pin + 1, "to": top, "pmLogs": quiet, "replicaWordsAtTopEqualPin": vals["hyperlend@top"] == vals["hyperlend"]}
    ref = vals["hyperlend"]
    res["diffs"] = {h: [(hex(slist[i]), hex(ref[i]), hex(v[i])) for i in range(len(slist)) if v[i] != ref[i]] for h, v in vals.items() if h != "hyperlend"}
    res["nonzero"] = sum(1 for v in ref if v)
    from collections import Counter
    res["nonzeroByKind"] = dict(Counter(slots[slist[i]][0] for i in range(len(slist)) if ref[i]))
    res["words"] = {hex(slist[i]): hex(ref[i]) for i in range(len(slist))}
    res["wordsSha256"] = hashlib.sha256(json.dumps(res["words"], sort_keys=True).encode()).hexdigest()
    json.dump(res, open(sys.argv[1], "w"))
    print(json.dumps({k: res[k] for k in ("pin", "nSlots", "hosts", "quiet", "nonzero", "nonzeroByKind")}, indent=1))
    print({h: len(v) for h, v in res["diffs"].items()})
