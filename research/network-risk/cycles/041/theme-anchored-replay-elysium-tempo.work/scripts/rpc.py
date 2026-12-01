"""Minimal JSON-RPC client with a call log (written for this unit)."""
import json, ssl, time, urllib.request
_ctx = ssl.create_default_context()
CALLS = []
def rpc1(url, method, params, timeout=30):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r: d = json.load(r)
    CALLS.append((round(time.time(), 1), url, method))
    if "error" in d: raise RuntimeError(f"{method}: {json.dumps(d['error'])[:300]}")
    return d.get("result")
def rpc(urls, method, params, timeout=30, tries=3):
    if isinstance(urls, str): urls = [urls]
    err = None
    for a in range(tries):
        for u in urls:
            try:
                r = rpc1(u, method, params, timeout)
                if r is None: raise RuntimeError("null result")
                return r, u
            except Exception as e: err = f"{u}: {str(e)[:300]}"
        time.sleep(1 + 2 * a)
    raise RuntimeError(err)
