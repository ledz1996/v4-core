"""Small JSON-RPC helpers (standard library only)."""
import json, ssl, urllib.request, time
_ctx = ssl.create_default_context()
def post(url, body, timeout=60):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json", "user-agent": "curl/8"})
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r: return json.load(r)
        except Exception as e: last = e; time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"{url}: {last}")
def call(url, method, params):
    d = post(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    if "error" in d: raise RuntimeError(f"{method}: {d['error']}")
    return d["result"]
def batch(url, calls):
    d = post(url, [{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(calls)])
    if not isinstance(d, list): raise RuntimeError(f"batch: {str(d)[:200]}")
    d = {x["id"]: x for x in d}
    out = []
    for i in range(len(calls)):
        if "error" in d[i]: raise RuntimeError(f"batch {calls[i][0]}: {d[i]['error']}")
        out.append(d[i]["result"])
    return out
