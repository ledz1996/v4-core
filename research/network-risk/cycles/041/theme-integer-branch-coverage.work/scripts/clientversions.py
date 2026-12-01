"""Ask every endpoint of state/networks.json for web3_clientVersion and the newest block. Read-only.
usage: clientversions.py <out.json>"""
import sys, os, json, time, concurrent.futures as cf
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../../tools/opdiff'))
from evm import rpc, networks
def one(n):
    cid, name, url = n; r = {'chainId': cid, 'name': name, 'rpc': url, 'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    try: r['clientVersion'] = rpc(url, 'web3_clientVersion', [], timeout=30)
    except Exception as e: r['clientVersionError'] = str(e)[:200]
    try:
        b = rpc(url, 'eth_getBlockByNumber', ['latest', False], timeout=30); r['block'] = int(b['number'], 16); r['hash'] = b['hash']
    except Exception as e: r['blockError'] = str(e)[:200]
    return r
with cf.ThreadPoolExecutor(8) as ex: res = list(ex.map(one, networks()))
json.dump(res, open(sys.argv[1], 'w'), indent=1)
for r in res: print(r['chainId'], r['name'], '|', r.get('clientVersion', r.get('clientVersionError')), '|', r.get('block'), r.get('hash', r.get('blockError', ''))[:18])
