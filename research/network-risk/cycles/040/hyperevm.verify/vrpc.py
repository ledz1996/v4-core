"""RPC helper for the hyperevm verifier. Standard library only. Written in cycle 40 by the verifier; shares no code with tools/opdiff."""
import json, ssl, time, urllib.request
HOSTS = {
 "official": "https://rpc.hyperliquid.xyz/evm",
 "hypurr": "https://rpc.hypurrscan.io",
 "hyperlend": "https://rpc.hyperlend.finance/archive",
 "purroof": "https://rpc.purroofgroup.com",
 "drpc": "https://hyperliquid.drpc.org",
 "thirdweb": "https://999.rpc.thirdweb.com",
 "eth": "https://ethereum-rpc.publicnode.com",
}
PM = "0x12d4fd9c5dedd00ab8a0bce2cf0167bbf94b6b1f"
_ctx = ssl.create_default_context()
def post(url, body, timeout=60):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r:
        return json.load(r)
def call(host, method, params, tries=6):
    url = HOSTS.get(host, host); err = None
    for i in range(tries):
        try:
            d = post(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            if "error" in d:
                err = d["error"]
                m = str(err).lower()
                if "rate" in m or "limit" in m or "busy" in m or "timeout" in m: time.sleep(1.5 * (i + 1)); continue
                raise RuntimeError(f"{method}: {err}")
            return d["result"]
        except RuntimeError: raise
        except Exception as e:
            err = e; time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{host} {method}: {err}")
def batch(host, reqs, tries=6):
    """reqs: list of (method, params). Returns list of results in order; raises on any error."""
    url = HOSTS.get(host, host); err = None
    body = [{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(reqs)]
    for t in range(tries):
        try:
            d = post(url, body)
            if isinstance(d, dict): err = d; time.sleep(1.5 * (t + 1)); continue
            by = {x["id"]: x for x in d}
            if any("error" in by[i] for i in range(len(reqs))):
                err = [by[i]["error"] for i in range(len(reqs)) if "error" in by[i]][0]
                m = str(err).lower()
                if "rate" in m or "limit" in m or "busy" in m: time.sleep(2 * (t + 1)); continue
                raise RuntimeError(str(err))
            return [by[i]["result"] for i in range(len(reqs))]
        except RuntimeError: raise
        except Exception as e:
            err = e; time.sleep(1.5 * (t + 1))
    raise RuntimeError(f"{host} batch: {err}")
