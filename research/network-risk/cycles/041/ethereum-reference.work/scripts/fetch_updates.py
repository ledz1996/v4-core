"""Fetch light client updates for periods [a, b] from one beacon operator, 64 per request, into one gzip file."""
import sys, json, gzip, urllib.request, ssl, hashlib, time
base, a, b, outp = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
ctx = ssl.create_default_context(); out = []
def get(u):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"user-agent": "curl/8", "accept": "application/json"}), timeout=120, context=ctx) as r: return json.load(r)
        except Exception as e: err = e; time.sleep(2 * (i + 1))
    raise RuntimeError(f"{u}: {err}")
ver = get(base + "/eth/v1/node/version")["data"]["version"]
p = a
while p <= b:
    n = min(64, b - p + 1); d = get(f"{base}/eth/v1/beacon/light_client/updates?start_period={p}&count={n}")
    if not isinstance(d, list) or not d: raise RuntimeError(f"period {p}: {str(d)[:200]}")
    out += d; p += len(d)
raw = json.dumps(out, separators=(",", ":")).encode()
with gzip.open(outp, "wb") as f: f.write(raw)
print(json.dumps({"operator": base, "version": ver, "versionAfter": get(base + "/eth/v1/node/version")["data"]["version"], "updates": len(out),
                  "firstPeriod": int(out[0]["data"]["attested_header"]["beacon"]["slot"]) // 8192, "lastPeriod": int(out[-1]["data"]["attested_header"]["beacon"]["slot"]) // 8192,
                  "jsonSha256": hashlib.sha256(raw).hexdigest(), "file": outp}))
