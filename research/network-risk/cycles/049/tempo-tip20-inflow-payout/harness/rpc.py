import json, urllib.request, urllib.error, time
URL = "https://rpc.mainnet.tempo.xyz"
def rpc(method, params, url=URL, timeout=60):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "rpc-probe/1.0"})
    time.sleep(0.4)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": {"code": e.code, "message": e.read()[:300].decode(errors="replace")}}
