# Differential runner: eth_call with the SrcProbe runtime in a state override, batched JSON-RPC, read-only.
# usage: python3 run_diff.py <target> <cases.jsonl> <runid> [--block latest|pin] [--batch N] [--sleep S] [--only-ids file]
#        [--want-client substr] [--max-tries N] [--url URL]
#   target: anvil | celo | arbitrum | robinhood | elysium | polygon | bsc | avalanche (or any name with --url)
# Records under raw/<target>/<runid>/: manifest.json, batch_NNNN_tK.calls.json (id, fn, calldata; the override code is
# identified by sha256 in the manifest) and batch_NNNN_tK.resp.json (response body verbatim).
# Writes results/<target>.<runid>.summary.json with every comparison against the expected value of the case file.
import sys, os, json, time, hashlib, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe, nets

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..'))


def arg(name, default=None):
    if name in sys.argv:
        return sys.argv[sys.argv.index(name) + 1]
    return default


target, casefile, runid = sys.argv[1], sys.argv[2], sys.argv[3]
BLOCK = arg('--block', 'pin')
BATCH = int(arg('--batch', '16'))
SLEEP = float(arg('--sleep', '0.4'))
WANT = arg('--want-client')
MAXTRY = int(arg('--max-tries', '1'))
ONLY = arg('--only-ids')
REPEAT = int(arg('--repeat', '0'))            # send each batch this many times (endpoints that route every call separately)
UNTIL = int(arg('--until-clients', '0'))      # repeat each batch until this many distinct client builds answered it
URL = arg('--url')
if URL is None:
    short2name = {s: n for n, s, _ in nets.GO}
    URL = nets.url(short2name[target])
outdir = os.path.join(ROOT, 'raw', target, runid)
os.makedirs(outdir, exist_ok=True)


def post(body, timeout=60):
    data = json.dumps(body).encode()
    req = urllib.request.Request(URL, data=data, headers={'content-type': 'application/json', 'user-agent': 'rpc-probe/1.0'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_args(c):
    out = []
    for a in c['args']:
        if isinstance(a, bool):
            out.append(a)
        elif isinstance(a, list):
            out.append([int(x) for x in a])
        else:
            out.append(int(a))
    return out


def norm(x):
    """JSON-RPC answer -> ('return'|'revert'|'error', hex)"""
    if 'result' in x and x['result'] is not None:
        return ['return', x['result'][2:]]
    e = x.get('error') or {}
    msg = (e.get('message') or '').lower()
    d = e.get('data')
    if isinstance(d, str) and d.startswith('0x'):
        return ['revert', d[2:]]
    if 'revert' in msg or e.get('code') == 3:
        return ['revert', '']
    return ['error', json.dumps(e)[:300]]


cases = [json.loads(l) for l in open(casefile)]
if ONLY:
    ids = set(json.load(open(ONLY)))
    cases = [c for c in cases if c['id'] in ids]

manifest = {'target': target, 'url': URL, 'runid': runid, 'casefile': os.path.relpath(casefile, ROOT), 'cases': len(cases),
            'probe_code_sha256': hashlib.sha256(bytes.fromhex(probe.CODE_HEX)).hexdigest(), 'scratch_address': probe.SCRATCH,
            'repeat': REPEAT, 'until_clients': UNTIL, 'max_tries': MAXTRY, 'batch': BATCH, 'started': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'want_client': WANT}
blk = 'latest'
try:
    head = json.loads(post([{"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []},
                            {"jsonrpc": "2.0", "id": 2, "method": "web3_clientVersion", "params": []},
                            {"jsonrpc": "2.0", "id": 3, "method": "eth_chainId", "params": []}]))
    head = {x['id']: x.get('result') for x in head}
    manifest['head'] = head
    if BLOCK == 'pin' and head.get(1):
        blk = hex(max(0, int(head[1], 16) - 3))
    elif BLOCK not in ('pin', 'latest'):
        blk = BLOCK
except Exception as e:
    manifest['head_error'] = repr(e)[:200]
manifest['block'] = blk
json.dump(manifest, open(os.path.join(outdir, 'manifest.json'), 'w'), indent=1)

results = {}        # id -> list of {client, got}
clients = {}
cv_single = {}
errors = []
nb = (len(cases) + BATCH - 1) // BATCH
t0 = time.time()
def build(chunk):
    body = [{"jsonrpc": "2.0", "id": 900001, "method": "web3_clientVersion", "params": []}]
    calls = []
    for c in chunk:
        b = probe.rpc_body(c['fn'], parse_args(c), block=blk, rid=c['id'])
        body.append(b)
        calls.append({'id': c['id'], 'fn': c['fn'], 'data': b['params'][0]['data']})
    body.append({"jsonrpc": "2.0", "id": 900002, "method": "web3_clientVersion", "params": []})
    return body, calls


def repin():
    global blk
    try:
        h = json.loads(post({"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}))
        blk = hex(max(0, int(h['result'], 16) - 3))
        repins.append(blk)
    except Exception as e:
        errors.append({'repin': repr(e)[:100]})


repins = []
refused = None
STALE = ('archive requests', 'missing trie node', 'header not found', 'not available', 'unknown block', 'pruned', 'state is not available', 'historical state')
for bi in range(nb):
    chunk = cases[bi * BATCH:(bi + 1) * BATCH]
    body, calls = build(chunk)
    stale_retries = 0
    got_wanted = False
    seen_here = set()
    for attempt in range(REPEAT if REPEAT else (MAXTRY if (WANT or UNTIL) else 1)):
        raw = None
        for retry in range(4):
            try:
                raw = post(body)
                break
            except urllib.error.HTTPError as e:
                errors.append({'batch': bi, 'attempt': attempt, 'http': e.code, 'body': e.read()[:200].decode('latin1')})
                if e.code in (403, 405, 429):
                    # HUNT rule 2: a refusal is recorded and the endpoint is not used further for this method
                    refused = {'batch': bi, 'attempt': attempt, 'http': e.code}
                    break
                time.sleep(3 + 4 * retry)
            except Exception as e:
                errors.append({'batch': bi, 'attempt': attempt, 'exc': repr(e)[:200]})
                time.sleep(3 + 4 * retry)
        time.sleep(SLEEP)
        if refused:
            break
        if raw is None:
            continue
        tagname = 'batch_%04d_t%d' % (bi, attempt)
        open(os.path.join(outdir, tagname + '.resp.json'), 'wb').write(raw)
        json.dump({'block': blk, 'calls': calls}, open(os.path.join(outdir, tagname + '.calls.json'), 'w'))
        try:
            j = json.loads(raw)
        except Exception as e:
            errors.append({'batch': bi, 'attempt': attempt, 'parse': repr(e)[:100], 'head': raw[:200].decode('latin1')})
            continue
        if isinstance(j, dict):
            errors.append({'batch': bi, 'attempt': attempt, 'nonbatch': json.dumps(j)[:300]})
            if 'pin' == BLOCK and blk != 'latest' and attempt == 0 and bi == 0:
                pass
            continue
        byid = {x.get('id'): x for x in j}
        if BLOCK == 'pin' and stale_retries < 3 and any(any(w in json.dumps(x.get('error', '')).lower() for w in STALE) for x in j if 'error' in x):
            stale_retries += 1
            repin()
            body, calls = build(chunk)
            raw2 = None
            try:
                raw2 = post(body)
            except Exception as e:
                errors.append({'batch': bi, 'repin_retry_exc': repr(e)[:150]})
            time.sleep(SLEEP)
            if raw2 is not None:
                tagname = tagname + '_repin%d' % stale_retries
                open(os.path.join(outdir, tagname + '.resp.json'), 'wb').write(raw2)
                json.dump({'block': blk, 'calls': calls}, open(os.path.join(outdir, tagname + '.calls.json'), 'w'))
                try:
                    j = json.loads(raw2)
                    if isinstance(j, list):
                        byid = {x.get('id'): x for x in j}
                except Exception as e:
                    errors.append({'batch': bi, 'repin_parse': repr(e)[:100]})
        cv1 = (byid.get(900001) or {}).get('result')
        cv2 = (byid.get(900002) or {}).get('result')
        cv = cv1 if cv1 == cv2 else '%s | %s' % (cv1, cv2)
        for one in (cv1, cv2):
            cv_single[str(one)] = cv_single.get(str(one), 0) + 1
        clients[cv] = clients.get(cv, 0) + 1
        for c in chunk:
            x = byid.get(c['id'])
            if x is None:
                errors.append({'batch': bi, 'attempt': attempt, 'missing_id': c['id']})
                continue
            results.setdefault(c['id'], []).append({'client': cv, 'got': norm(x)})
        seen_here.add(cv)
        if REPEAT:
            continue
        if UNTIL:
            if len(seen_here) >= UNTIL:
                break
            continue
        if WANT is None or (cv and WANT in cv):
            got_wanted = True
            if WANT:
                break
    if refused:
        print('endpoint refused (HTTP %d) at batch %d: stopping this run' % (refused['http'], bi), flush=True)
        break
    if bi % 20 == 0:
        print('batch', bi, nb, round(time.time() - t0), 's', 'clients', clients, 'errors', len(errors), flush=True)

diffs = []
ok = 0
rpc_err = 0
missing = 0
per_client = {}
for c in cases:
    rs = results.get(c['id'])
    if not rs:
        missing += 1
        continue
    for r in rs:
        pc = per_client.setdefault(r['client'], {'compared': 0, 'agree': 0, 'differ': 0, 'rpc_error': 0})
        if r['got'][0] == 'error':
            rpc_err += 1; pc['rpc_error'] += 1
            diffs.append({'id': c['id'], 'fn': c['fn'], 'args': c['args'], 'expect': c['expect'], 'got': r['got'], 'client': r['client'], 'kind': 'rpc_error'})
            continue
        pc['compared'] += 1
        if r['got'] == c['expect']:
            ok += 1; pc['agree'] += 1
        else:
            pc['differ'] += 1
            diffs.append({'id': c['id'], 'fn': c['fn'], 'args': c['args'], 'expect': c['expect'], 'got': r['got'], 'client': r['client'], 'kind': 'DIFF'})
answers_per_case = sorted(len(v) for v in results.values())
summary = {'answers_per_case_min_median_max': [answers_per_case[0], answers_per_case[len(answers_per_case) // 2], answers_per_case[-1]] if answers_per_case else None,
           'target': target, 'url': URL, 'runid': runid, 'block': manifest['block'], 'stopped_on_refusal': refused, 'repinned_blocks': repins, 'cases': len(cases), 'answers_agreeing': ok,
           'answers_differing': sum(1 for d in diffs if d['kind'] == 'DIFF'), 'rpc_errors': rpc_err, 'cases_without_answer': missing,
           'per_client': per_client, 'client_batches': clients, 'client_version_answers': cv_single, 'transport_errors': errors[:50], 'transport_error_count': len(errors),
           'diffs': diffs[:400], 'seconds': round(time.time() - t0), 'raw_dir': os.path.relpath(outdir, ROOT)}
json.dump(summary, open(os.path.join(ROOT, 'results', '%s.%s.summary.json' % (target, runid)), 'w'), indent=1)
print(json.dumps({k: summary[k] for k in ('target', 'block', 'cases', 'answers_agreeing', 'answers_differing', 'rpc_errors',
                                          'cases_without_answer', 'per_client', 'transport_error_count', 'seconds')}, indent=1))
