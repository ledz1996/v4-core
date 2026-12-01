"""Read-only JSON-RPC helpers for the Arc capture (cycle 41, stablecoin-l1)."""
import json, ssl, time, urllib.request, gzip
import sha3
_ctx = ssl.create_default_context()
OFFICIAL = "https://rpc.mainnet.arc.io"; DRPC = "https://arc.drpc.org"; PUBLICNODE = "https://arc-rpc.publicnode.com"; TENDERLY = "https://arc.gateway.tenderly.co"
PM = "0x8366a39cc670b4001a1121b8f6a443a643e40951"
POSM = "0x6049c9a0e26405c0985f9e3685c87d0ae917f82b"
CALLS = []
def keccak(b): return sha3.keccak_256(bytes(b)).digest()
def post(url, payload, timeout=40):
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"content-type": "application/json", "user-agent": "curl/8", "accept-encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r:
        raw = r.read()
        if r.headers.get("content-encoding") == "gzip": raw = gzip.decompress(raw)
    return json.loads(raw)
def rpc(url, method, params, timeout=40, tries=4):
    err = None
    for k in range(tries):
        try:
            d = post(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout)
            if "error" in d: raise RuntimeError(str(d["error"])[:200])
            CALLS.append((round(time.time(), 1), url, method)); return d["result"]
        except Exception as e:
            err = e; time.sleep(0.6 + 1.2 * k)
    raise RuntimeError(f"{url} {method}: {err}")
def batch(url, reqs, timeout=60, tries=8, chunk=10, pace=0.12):
    out = []
    for i in range(0, len(reqs), chunk):
        part = reqs[i:i + chunk]; err = None
        for k in range(tries):
            try:
                d = post(url, [{"jsonrpc": "2.0", "id": j, "method": m, "params": p} for j, (m, p) in enumerate(part)], timeout)
                if isinstance(d, dict): raise RuntimeError(str(d)[:200])
                res = [None] * len(part)
                for x in d:
                    if "error" in x: raise RuntimeError(str(x["error"])[:200])
                    res[x["id"]] = x["result"]
                time.sleep(pace); out += res; CALLS.append((round(time.time(), 1), url, "batch:" + part[0][0])); err = None; break
            except Exception as e:
                err = e; time.sleep(1 + 2 * k)
        if err: raise RuntimeError(f"{url} batch: {err}")
    return out
