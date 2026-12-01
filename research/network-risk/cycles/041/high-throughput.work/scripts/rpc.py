"""Shared read-only JSON-RPC helper for this unit. No keys, no transactions."""
import json, time, urllib.request
UA = 'readonly-review-client'
def rpc(url, method, params, timeout=60, retries=4):
    last = None
    for k in range(retries):
        try:
            req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
            r = urllib.request.urlopen(urllib.request.Request(url, req, {'content-type': 'application/json', 'user-agent': UA}), timeout=timeout)
            j = json.loads(r.read())
            if 'error' in j: raise RuntimeError('rpc error ' + json.dumps(j['error'])[:300])
            return j['result']
        except Exception as e:
            last = e
            s = str(e)
            if 'rpc error' in s and '429' not in s and 'rate' not in s.lower(): raise
            time.sleep(1.5 * (k + 1))
    raise last
def batch(url, calls, timeout=120):
    req = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(calls)]).encode()
    r = urllib.request.urlopen(urllib.request.Request(url, req, {'content-type': 'application/json', 'user-agent': UA}), timeout=timeout)
    j = json.loads(r.read())
    if isinstance(j, dict): raise RuntimeError('batch refused ' + json.dumps(j)[:300])
    j.sort(key=lambda x: x['id'])
    return j
