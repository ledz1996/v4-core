"""Minimal JSON-RPC helper for this cycle. No retries hidden: every failure is raised after 5 tries."""
import json, time, urllib.request, os
EP = {'A': 'https://rpc.hyperlend.finance/archive', 'B': 'https://rpc.purroofgroup.com', 'O': 'https://rpc.hyperliquid.xyz/evm'}
PM = '0x12d4fd9c5dedd00ab8a0bce2cf0167bbf94b6b1f'
PIN = 52640000
def post(ep, payload, timeout=120):
    url = EP.get(ep, ep)
    data = json.dumps(payload).encode()
    last = None
    for i in range(6):
        try:
            req = urllib.request.Request(url, data=data, headers={'content-type': 'application/json', 'user-agent': 'curl/8'})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as e:
            last = e; time.sleep(1.5 * (i + 1))
    raise RuntimeError(f'{url}: {last}')
def call(ep, method, params, timeout=120):
    r = post(ep, {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout)
    if 'error' in r: raise RuntimeError(f'{method}: {r["error"]}')
    return r['result']
def batch(ep, calls, timeout=120):
    r = post(ep, [{'jsonrpc': '2.0', 'id': i, 'method': m, 'params': p} for i, (m, p) in enumerate(calls)], timeout)
    if isinstance(r, dict): raise RuntimeError(str(r)[:300])
    r.sort(key=lambda x: x['id'])
    return r
