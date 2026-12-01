# Which backend answers forno.celo.org, and is it sticky per HTTP connection? (read-only, web3_clientVersion only)
import json, urllib.request, time, sys, os, http.client, ssl
from urllib.parse import urlparse
URL = 'https://forno.celo.org'
body = json.dumps({"jsonrpc":"2.0","id":1,"method":"web3_clientVersion","params":[]}).encode()
out = []
# (a) fresh connection per request
for i in range(12):
    req = urllib.request.Request(URL, data=body, headers={'content-type':'application/json','user-agent':'rpc-probe/1.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        out.append(('fresh', json.loads(r.read()).get('result')))
    time.sleep(0.4)
# (b) one opener with keep-alive handler chain (urllib does not keep alive; use a single proxy tunnel via http.client if the proxy env allows)
print(json.dumps(out, indent=0))
from collections import Counter
print(Counter(v for _, v in out))
