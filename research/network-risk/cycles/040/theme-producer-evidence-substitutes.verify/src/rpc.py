"""Minimal JSON-RPC helper of the cycle 40 verifier. Standard library only; shares nothing with tools/opdiff."""
import json, ssl, sys, time, urllib.request, hashlib
def rpc(url, method, params, timeout=40, tries=3):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"})
            with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
                d = json.load(r)
            if "error" in d: raise RuntimeError(f"{method}: {d['error']}")
            return d["result"]
        except Exception as e:
            last = e; time.sleep(1.5 * (i + 1))
    raise last
def sha(b): return hashlib.sha256(b).hexdigest()
