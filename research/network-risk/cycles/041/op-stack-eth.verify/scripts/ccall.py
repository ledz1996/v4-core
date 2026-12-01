import json, subprocess, time
def call(url, method, params, tries=4):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    for t in range(tries):
        r = subprocess.run(["curl", "-s", "--max-time", "30", "-X", "POST", "-H", "content-type: application/json", "--data-binary", "@-", url], input=body, capture_output=True, text=True)
        try:
            d = json.loads(r.stdout)
            if "error" in d: raise RuntimeError(str(d["error"])[:200])
            return d["result"]
        except Exception as e:
            err = e; time.sleep(3 + 4 * t)
    raise RuntimeError(f"{url} {method}: {err}")
