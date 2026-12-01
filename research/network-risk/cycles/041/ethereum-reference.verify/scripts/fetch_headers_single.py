import sys, json, urllib.request, time
from concurrent.futures import ThreadPoolExecutor
url, lo, hi, outp = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
def get(n):
    for a in range(20):
        try:
            req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": n, "method": "eth_getBlockByNumber", "params": [hex(n), False]}).encode(), headers={'content-type': 'application/json', 'user-agent': 'curl/8'})
            h = json.loads(urllib.request.urlopen(req, timeout=30).read())['result']; h.pop('transactions', None); return h
        except Exception as e:
            time.sleep(1 + a)
    raise SystemExit('fail %d' % n)
with ThreadPoolExecutor(3) as ex:
    hs = list(ex.map(get, range(lo, hi+1)))
with open(outp, 'w') as f:
    for h in hs: f.write(json.dumps(h) + '\n')
print('done', len(hs))
