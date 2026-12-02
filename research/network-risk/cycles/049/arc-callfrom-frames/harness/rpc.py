"""Minimal read-only JSON-RPC helper (Arc endpoint from state/networks.json). Logs every call to raw/."""
import json, time, urllib.request, hashlib
RPC = "https://rpc.mainnet.arc.io"
_id = 0
_log = None
def set_log(path):
    global _log
    _log = open(path, "a")
def rpc(method, params, tag=None):
    global _id
    _id += 1
    body = json.dumps({"jsonrpc": "2.0", "id": _id, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json", "User-Agent": "rpc-client"})
    time.sleep(0.3)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            ans = json.loads(r.read())
    except Exception as e:
        ans = {"transport_error": repr(e)}
    if _log:
        short = json.dumps(params)
        if len(short) > 1500:
            short = short[:300] + "...<truncated>"
        a = json.dumps(ans)
        if len(a) > 6000:
            a = a[:6000] + "...<truncated>"
        _log.write(json.dumps({"tag": tag, "method": method, "params": short, "answer": a}) + "\n")
        _log.flush()
    return ans
