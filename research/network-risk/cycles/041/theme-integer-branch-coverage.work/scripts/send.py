"""Send a vector file to the networks of state/networks.json through the battery dispatcher by eth_call with a state
override (read-only: nothing is deployed, no transaction is sent). Each network's run is bracketed by
web3_clientVersion and the newest block, read before and after. The expected words come from a file (expect.py) and
every differing word is saved in full. A record whose expected word could not be read from the answer is an error,
not a match. usage: send.py <vectors.txt> <expected.txt> <out.json> [chainId ...]
Rerun for one endpoint: RPC_URL=<url> python3 send.py <vectors.txt> <expected.txt> <out.json> <chainId>"""
import sys, os, json, time, hashlib, concurrent.futures as cf
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../../tools/opdiff'))
import battery
from evm import rpc, call_code, networks
vecf, expf, out = sys.argv[1:4]; only = set(map(int, sys.argv[4:]))
V = []; E = []; SRC = []
for l, e in zip(open(vecf), open(expf)):
    p = l.split()
    if len(p) >= 4 and p[0] in battery.ID and e.strip() != '-':
        V.append((p[0], int(p[1], 16), int(p[2], 16), int(p[3], 16))); E.append(int(e, 16)); SRC.append(l.split('#', 1)[1].strip() if '#' in l else '')
code = battery.dispatcher()
def bracket(url):
    r = {'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    try: r['clientVersion'] = rpc(url, 'web3_clientVersion', [], timeout=30)
    except Exception as e: r['clientVersionError'] = str(e)[:160]
    try:
        b = rpc(url, 'eth_getBlockByNumber', ['latest', False], timeout=30); r['block'] = int(b['number'], 16); r['hash'] = b['hash']
    except Exception as e: r['blockError'] = str(e)[:160]
    return r
def run(url, size):
    bad = []; errors = []; done = 0
    for i in range(0, len(V), size):
        batch = V[i:i + size]
        try: res = call_code(url, code, battery.encode(batch))
        except Exception as e: errors.append({'at': i, 'n': len(batch), 'error': str(e)[:200]}); continue
        if len(res) != 32 * len(batch): errors.append({'at': i, 'n': len(batch), 'error': f'answer of {len(res)} bytes'}); continue
        for k, t in enumerate(batch):
            got = int.from_bytes(res[32 * k:32 * k + 32], 'big')
            if got != E[i + k]: bad.append({'index': i + k, 'op': t[0], 'a': hex(t[1]), 'b': hex(t[2]), 'c': hex(t[3]), 'got': hex(got), 'want': hex(E[i + k]), 'src': SRC[i + k]})
        done += len(batch)
    return done, bad, errors
def work(n):
    cid, name, url = n; url = os.environ.get('RPC_URL', url)
    before = bracket(url); done, bad, errors = run(url, 400)
    if errors:  # second pass, smaller batches, only for what failed
        global V, E
        retry_idx = [j for e in errors for j in range(e['at'], e['at'] + e['n'])]; errors2 = []
        for q in range(0, len(retry_idx), 80):
            part = retry_idx[q:q + 80]
            try:
                res = call_code(url, code, battery.encode([V[j] for j in part]))
                if len(res) != 32 * len(part): raise RuntimeError(f'answer of {len(res)} bytes')
                for k, j in enumerate(part):
                    got = int.from_bytes(res[32 * k:32 * k + 32], 'big')
                    if got != E[j]: bad.append({'index': j, 'op': V[j][0], 'a': hex(V[j][1]), 'b': hex(V[j][2]), 'c': hex(V[j][3]), 'got': hex(got), 'want': hex(E[j]), 'src': SRC[j]})
                done += len(part)
            except Exception as e: errors2.append({'at': part[0], 'n': len(part), 'error': str(e)[:200]})
        errors = errors2
    after = bracket(url)
    return {'chainId': cid, 'name': name, 'rpc': url, 'before': before, 'after': after, 'buildUnchangedDuringRun': before.get('clientVersion') == after.get('clientVersion') and 'clientVersion' in before,
            'vectors': len(V), 'ran': done, 'mismatchCount': len(bad), 'mismatches': bad, 'errors': errors}
nets = [n for n in networks() if not only or n[0] in only]; res = []
with cf.ThreadPoolExecutor(7) as ex:
    for r in ex.map(work, nets):
        print(f"{r['chainId']:>8} {r['name']:16} ran {r['ran']}/{r['vectors']} mismatches {r['mismatchCount']} errors {len(r['errors'])} | {r['before'].get('clientVersion', '?')[:60]} | same build after: {r['buildUnchangedDuringRun']}", flush=True); res.append(r)
json.dump({'vectorFile': vecf, 'vectorSha256': hashlib.sha256(open(vecf, 'rb').read()).hexdigest(), 'expectedSha256': hashlib.sha256(open(expf, 'rb').read()).hexdigest(),
           'dispatcherSha256': hashlib.sha256(code).hexdigest(), 'vectors': len(V), 'results': res}, open(out, 'w'), indent=1)
