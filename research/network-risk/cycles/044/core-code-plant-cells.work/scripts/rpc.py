"""Minimal JSON-RPC helper over curl (the agent proxy needs the system CA bundle that curl is configured for).
Read-only calls only."""
import json, subprocess, time
def call(url, method, params, timeout=40):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    p = subprocess.run(["curl", "-sS", "-m", str(timeout), "-H", "content-type: application/json", "-d", body, url],
                       capture_output=True, text=True)
    if p.returncode != 0:
        return {"transportError": p.stderr.strip()[:300]}
    try:
        return json.loads(p.stdout)
    except Exception:
        return {"notJson": p.stdout[:300]}
