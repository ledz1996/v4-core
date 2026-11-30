#!/usr/bin/env python3
# Verifier's own JSON-RPC helper. No import from tools/opdiff or from the researcher's scripts.
import json, subprocess, sys, time, hashlib
EP = {
 'monadxyz': 'https://rpc.monad.xyz',
 'rpc1': 'https://rpc1.monad.xyz',
 'rpc3': 'https://rpc3.monad.xyz',
 'infra': 'https://rpc-mainnet.monadinfra.com',
 'ankr': 'https://rpc.ankr.com/monad_mainnet',
 'drpc': 'https://monad.drpc.org',
 'alchemy': 'https://monad-mainnet.g.alchemy.com/v2/demo',
}
def call(ep, method, params, timeout=40, retries=3):
    url = EP.get(ep, ep)
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})
    last = None
    for i in range(retries):
        p = subprocess.run(['curl', '-sS', '--noproxy', '127.0.0.1', '-m', str(timeout), '-H', 'content-type: application/json', '--data-binary', '@-', url],
                           input=body.encode(), capture_output=True)
        try:
            return json.loads(p.stdout)
        except Exception as e:
            last = (p.stdout[:200], p.stderr[:200])
            time.sleep(1 + i)
    return {'error': {'message': 'transport', 'detail': str(last)}}
def batch(ep, reqs, timeout=60, retries=3):
    url = EP.get(ep, ep)
    body = json.dumps([{'jsonrpc': '2.0', 'id': i, 'method': m, 'params': p} for i, (m, p) in enumerate(reqs)])
    for i in range(retries):
        p = subprocess.run(['curl', '-sS', '--noproxy', '127.0.0.1', '-m', str(timeout), '-H', 'content-type: application/json', '--data-binary', '@-', url],
                           input=body.encode(), capture_output=True)
        try:
            r = json.loads(p.stdout)
            if isinstance(r, list):
                r.sort(key=lambda x: x.get('id', 0)); return r
        except Exception:
            pass
        time.sleep(1 + i)
    return None
if __name__ == '__main__':
    ep, method = sys.argv[1], sys.argv[2]
    params = json.loads(sys.argv[3]) if len(sys.argv) > 3 else []
    print(json.dumps(call(ep, method, params)))
