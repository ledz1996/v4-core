import json, urllib.request, urllib.error, time
URL = "https://rpc.mainnet.tempo.xyz"
LOG = []
def rpc(method, params, url=URL, timeout=90):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "rpc-probe/1.0"})
    time.sleep(0.4)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read())
    except urllib.error.HTTPError as e:
        out = {"error": {"code": e.code, "message": e.read()[:300].decode(errors="replace")}}
    LOG.append(method)
    return out
