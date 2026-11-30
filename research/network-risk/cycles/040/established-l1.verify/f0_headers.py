"""Finding 0 fact check: version strings that block producers wrote into header extraData, sampled through
providers the researcher did not use for this tally. usage: f0_headers.py <56|137> <count> <stride>"""
import sys, json, urllib.request, ssl
from vlib import rlp_dec, hx
cid = int(sys.argv[1]); count = int(sys.argv[2]); stride = int(sys.argv[3])
URL = {56: "https://bsc.blockrazor.xyz", 137: "https://polygon.gateway.tenderly.co"}[cid]
def batch(reqs):
    body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(reqs)]).encode()
    r = urllib.request.Request(URL, body, {"content-type": "application/json", "user-agent": "curl/8.5.0"})
    import time
    for a in range(6):
        try:
            with urllib.request.urlopen(r, timeout=40, context=ssl.create_default_context()) as f: d = json.load(f)
            break
        except Exception as e:
            if a == 5: raise
            time.sleep(2 + 2 * a)
    time.sleep(0.25)
    d.sort(key=lambda x: x["id"]); return [x.get("result") for x in d]
latest = int(batch([("eth_blockNumber", [])])[0], 16) - 20
nums = [latest - i * stride for i in range(count)]
tally = {}; miners = {}; raw = []
for i in range(0, len(nums), 10):
    for n, h in zip(nums[i:i + 10], batch([("eth_getBlockByNumber", [hex(n), False]) for n in nums[i:i + 10]])):
        if not h: continue
        ex = hx(h["extraData"]); van = ex[:32]
        try:
            it, end = rlp_dec(van.rstrip(b"\0") if cid == 56 else van)
            if isinstance(it, list):
                v = int.from_bytes(it[0], "big"); s = "%d.%d.%d %s" % (v >> 16, (v >> 8) & 255, v & 255, " ".join(x.decode("latin1") for x in it[1:]))
            else: s = "raw " + van.hex()
        except Exception:
            s = "undecoded " + van.rstrip(b"\0").decode("latin1", "replace")
        tally[s] = tally.get(s, 0) + 1
        miners.setdefault(h["miner"], set()).add(s)
        raw.append((n, h["hash"], h["miner"], h["extraData"][:66]))
out = dict(chain=cid, endpoint=URL, first=nums[-1], last=nums[0], stride=stride, headers=len(raw), tally=tally,
           producers={k: sorted(v) for k, v in miners.items()})
json.dump(dict(out, raw=raw), open(f"raw/findings/f0_headers_{cid}.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "producers"}, indent=1)); print("distinct miner fields", len(miners))
