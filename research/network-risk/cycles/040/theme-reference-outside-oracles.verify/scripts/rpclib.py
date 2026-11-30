"""JSON-RPC helper written for this verification. Read-only methods only."""
import json, ssl, urllib.request, time
_ctx = ssl.create_default_context(cafile='/root/.ccr/ca-bundle.crt')

def rpc(url, method, params, timeout=90, retries=5):
    last = None
    for k in range(retries):
        try:
            req = urllib.request.Request(url, data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).encode(),
                                         headers={'content-type': 'application/json', 'user-agent': 'curl/8'})
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r:
                j = json.load(r)
            if 'error' in j:
                msg = json.dumps(j['error'])[:400]
                if 'revert' in msg.lower() or 'execution' in msg.lower():
                    return {'error': j['error']}
                raise RuntimeError(msg)
            return {'result': j['result']}
        except Exception as e:  # noqa
            last = e; time.sleep(2.0 * (k + 1))
    raise last

def build(url):
    return rpc(url, 'web3_clientVersion', [])['result']

def head(url):
    b = rpc(url, 'eth_getBlockByNumber', ['latest', False])['result']
    return int(b['number'], 16), b['hash'], b['stateRoot']
