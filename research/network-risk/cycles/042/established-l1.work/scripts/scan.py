"""For each address in the given ranges: code length and balanceOf(target) at one pinned block; report every address that answers with 32 bytes,
and mark the ones whose answer equals the native balance of the target. Two targets are used so that a zero balance cannot hide a match.
usage: scan.py <tag> <rpc> <pm> <second target> <range> [<range> ...]   range = 0xSTART:COUNT"""
import sys, json, os, urllib.request, time
sys.path.insert(0, os.path.dirname(__file__))
from lib import rpc
tag, url, pm, t2 = sys.argv[1:5]; ranges = sys.argv[5:]
def batch(calls):
    body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(calls)]).encode()
    for _ in range(4):
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"}), timeout=60).read())
            if isinstance(r, list): return {x["id"]: x for x in r}
            last = r
        except Exception as e: last = str(e)
        time.sleep(2)
    raise SystemExit(f"batch refused: {last}")
head = int(rpc(url, "eth_blockNumber", [])["result"], 16); b = hex(head - 2)
nat = {a: int(rpc(url, "eth_getBalance", [a, b])["result"], 16) for a in (pm, t2)}
addrs = []
for r in ranges:
    s, c = r.split(":"); s = int(s, 16)
    addrs += ["0x%040x" % (s + i) for i in range(int(c))]
out = {"rpc": url, "block": int(b, 16), "native": {k: str(v) for k, v in nat.items()}, "ranges": ranges, "scanned": len(addrs), "withCode": [], "answers": [], "matches": [], "errors": 0}
for i in range(0, len(addrs), 40):
    chunk = addrs[i:i+40]; calls = []
    for a in chunk:
        calls.append(("eth_getCode", [a, b]))
        for t in (pm, t2): calls.append(("eth_call", [{"to": a, "data": "0x70a08231" + t[2:].rjust(64, "0"), "gas": hex(200000)}, b]))
    res = batch(calls)
    for j, a in enumerate(chunk):
        code = res[3*j].get("result"); 
        if code is None: out["errors"] += 1
        elif code != "0x": out["withCode"].append([a, (len(code) - 2) // 2])
        vals = []
        for k, t in enumerate((pm, t2)):
            x = res[3*j+1+k].get("result")
            vals.append(int(x, 16) if x and len(x) == 66 else None)
        if any(v is not None for v in vals):
            out["answers"].append([a, [None if v is None else str(v) for v in vals]])
            if vals[0] == nat[pm] and vals[1] == nat[t2]: out["matches"].append(a)
    time.sleep(0.3)
json.dump(out, open(f"raw/{tag}_scan.json", "w"), indent=1)
print(json.dumps({k: out[k] for k in ("rpc", "block", "native", "scanned", "errors", "matches")}), "\nwithCode", len(out["withCode"]), "\nanswers", out["answers"][:40])
