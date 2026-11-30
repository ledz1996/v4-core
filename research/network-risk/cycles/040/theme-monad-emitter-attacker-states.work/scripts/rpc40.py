"""Read-only JSON-RPC helper for this unit: retries, a log of every call, no keys. Standard library only."""
import json, time, urllib.request, os, itertools, threading
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(W, 'raw', 'rpc-calls.log')
EP = {'official': 'https://rpc.monad.xyz', 'rpc1': 'https://rpc1.monad.xyz', 'monadinfra': 'https://rpc-mainnet.monadinfra.com', 'drpc': 'https://monad-mainnet.drpc.org'}
PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'
_id = itertools.count(1); _lk = threading.Lock()
def rpc(url, m, p, timeout=90):
    body = json.dumps({'jsonrpc': '2.0', 'id': next(_id), 'method': m, 'params': p}).encode()
    req = urllib.request.Request(url, body, {'content-type': 'application/json', 'user-agent': 'rpc-client/1.0'})
    t = time.time(); err = None
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: d = json.loads(r.read())
    except Exception as e:
        err = repr(e)[:200]; d = {}
    with _lk:
        with open(LOG, 'a') as f: f.write(json.dumps({'t': round(t, 1), 'url': url, 'm': m, 'p': str(p)[:120], 'ok': 'result' in d, 'err': err or (str(d.get('error'))[:200] if 'error' in d else None)}) + '\n')
    if err: raise RuntimeError(err)
    if 'error' in d: raise RuntimeError(str(d['error'])[:300])
    return d['result']
def R(url, m, p, tries=6, timeout=90):
    last = None
    for k in range(tries):
        try: return rpc(url, m, p, timeout)
        except Exception as e:
            last = e
            s = str(e).lower()
            if 'range' in s or 'not supported' in s or 'not found' in s or 'not available' in s or 'unsupported' in s: raise
            time.sleep(2.0 * (k + 1))
    raise last
