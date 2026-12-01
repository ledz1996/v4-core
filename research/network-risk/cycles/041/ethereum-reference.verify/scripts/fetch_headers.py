import sys, json, urllib.request, time
url, lo, hi, outp = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
got = {}
BS = int(sys.argv[5]) if len(sys.argv) > 5 else 50
n = lo
with open(outp, 'w') as f:
    while n <= hi:
        batch = [{"jsonrpc": "2.0", "id": i, "method": "eth_getBlockByNumber", "params": [hex(i), False]} for i in range(n, min(n+BS, hi+1))]
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, data=json.dumps(batch).encode(), headers={'content-type': 'application/json', 'user-agent': 'curl/8'})
                r = json.loads(urllib.request.urlopen(req, timeout=60).read())
                assert isinstance(r, list) and all('result' in x and x['result'] for x in r), str(r)[:200]
                break
            except Exception as e:
                print('retry', n, str(e)[:120], file=sys.stderr); time.sleep(3)
        else:
            raise SystemExit('failed at %d' % n)
        for x in sorted(r, key=lambda x: x['id']):
            h = x['result']; h.pop('transactions', None)
            f.write(json.dumps(h) + '\n')
        n += BS
print('done', lo, hi)
