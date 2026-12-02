"""Read-only JSON-RPC to Arc's endpoint from state/networks.json. At most ~1 request per second.
On the first HTTP 429 (or a JSON-RPC rate-limit answer) it raises RateLimited and the caller stops (HUNT rule 12)."""
import json, time, urllib.request, urllib.error
RPC = "https://rpc.mainnet.arc.io"
_id = 0
_log = None
_last = 0.0
COUNT = {"n": 0}
class RateLimited(Exception):
    pass
def set_log(path):
    global _log
    _log = open(path, "a")
def rpc(method, params, tag=None):
    global _id, _last
    wait = 1.05 - (time.time() - _last)
    if wait > 0:
        time.sleep(wait)
    _id += 1
    body = json.dumps({"jsonrpc": "2.0", "id": _id, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json", "User-Agent": "rpc-client"})
    status = None
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            status = r.status
            ans = json.loads(r.read())
    except urllib.error.HTTPError as e:
        status = e.code
        ans = {"http_error": e.code, "body": e.read()[:500].decode("latin1")}
    except Exception as e:
        ans = {"transport_error": repr(e)}
    _last = time.time()
    COUNT["n"] += 1
    if _log:
        short = json.dumps(params)
        if len(short) > 1500:
            short = short[:300] + "...<truncated>"
        a = json.dumps(ans)
        if len(a) > 4000:
            a = a[:4000] + "...<truncated>"
        _log.write(json.dumps({"t": _last, "tag": tag, "method": method, "status": status, "params": short, "answer": a}) + "\n")
        _log.flush()
    err = json.dumps(ans.get("error", "")).lower() if isinstance(ans, dict) else ""
    if status == 429 or "rate limit" in err or "too many requests" in err:
        raise RateLimited("%s %s after %d requests" % (method, status, COUNT["n"]))
    return ans
