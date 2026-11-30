"""HyperEVM literal-operand MULMOD census over replica re-execution (read-only debug_traceBlockByNumber).
Usage: hl_lit.py <name> <block list file or a:b range> <threads> <fault true|false> <url1> [url2 ...]
Chunks of 50 blocks go to one replica URL each (round robin), bracketed with web3_clientVersion. Only counts are kept:
per (code address, pc, wide, class string) executions, blocks, first and last block, one example. Class string: one digit per
operand a, b, N: 0 stack operand, 1 PUSH elsewhere in the frame, 2 extended block literal, 3 strict block literal, +4 folded.
Per block the replica's header fields are kept for the comparison with the official endpoint. State is saved after every chunk."""
import json, sys, os, time, threading, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
name, spec, th, fault, urls = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5:]
TR = open(os.path.join(W, 'scripts', 'lit_tracer.js')).read().replace('FAULTPUSH13', fault)
if ':' in spec:
    a, b = map(int, spec.split(':')); blocks = list(range(a, b + 1))
else:
    blocks = sorted({int(l.split()[0]) for l in open(spec) if l.strip() and not l.startswith('#')})
SP = os.path.join(W, 'out', name + '.state.json')
st = json.load(open(SP)) if os.path.exists(SP) else {'done': [], 'failed': {}, 'm': {}, 'ad': {}, 'hdr': {}, 'brackets': [], 'txs': 0, 'n': 0, 'resync': 0, 'mism': 0, 'chk': 0, 'fault': fault}
done = set(st['done']); lock = threading.Lock()
DEADLINE = time.time() + float(os.environ.get('DEADLINE_S', '1e9'))

def ver(url):
    try: return rpc(url, 'web3_clientVersion', [], 30, 2)
    except Exception as e: return 'exc ' + str(e)[:80]

def one(url, bn):
    last = None
    for attempt in range(3):
        try:
            r = rpc(url, 'debug_traceBlockByNumber', [hex(bn), {"tracer": TR, "timeout": "300s"}], 400, 1)
            h = rpc(url, 'eth_getBlockByNumber', [hex(bn), False], 60, 2)
            if h: return bn, r, h, None
            last = 'no header'
        except Exception as e:
            last = 'exc ' + str(e)[:300]
        time.sleep(2 + 4 * attempt)
    return bn, None, None, last

def merge(bn, res, hdr, url):
    st['hdr'][str(bn)] = [hdr['hash'], hdr['receiptsRoot'], hdr['gasUsed'], len(hdr['transactions']), url.split('/')[2]]
    for i, t in enumerate(res):
        st['txs'] += 1
        tr = t.get('result')
        if not isinstance(tr, dict):
            st['failed'].setdefault(str(bn), []).append('tx %d: %s' % (i, json.dumps(t)[:200])); continue
        for k in ('n', 'resync', 'mism', 'chk'): st[k] += tr[k]
        for a, c in tr['ad'].items(): st['ad'][a] = st['ad'].get(a, 0) + c
        for k, v in tr['m'].items():
            e = st['m'].get(k)
            if e is None: e = st['m'][k] = {'n': 0, 'blocks': 0, 'first': bn, 'last': bn, 'ex': [bn, v[1], v[2], v[3]], '_lb': -1}
            e['n'] += v[0]; e['first'] = min(e['first'], bn); e['last'] = max(e['last'], bn)
            if e['_lb'] != bn: e['blocks'] += 1; e['_lb'] = bn

todo = [b for b in blocks if b not in done]
chunks = [todo[i:i + 50] for i in range(0, len(todo), 50)]
print(name, 'blocks', len(blocks), 'todo', len(todo), 'chunks', len(chunks), 'fault', fault, flush=True)

def run_chunk(ci):
    if time.time() > DEADLINE: return
    url = urls[ci % len(urls)]; ch = chunks[ci]
    v0 = ver(url)
    with cf.ThreadPoolExecutor(4) as ex: res = list(ex.map(lambda b: one(url, b), ch))
    v1 = ver(url)
    with lock:
        bad = 0
        for bn, r, h, err in res:
            if r is None: st['failed'][str(bn)] = [err, url]; bad += 1; continue
            st['failed'].pop(str(bn), None)
            merge(bn, r, h, url); st['done'].append(bn)
        st['brackets'].append({'url': url, 'first': ch[0], 'last': ch[-1], 'n': len(ch), 'before': v0, 'after': v1, 'bad': bad, 't': int(time.time())})
        tmp = SP + '.tmp'; json.dump(st, open(tmp, 'w')); os.replace(tmp, SP)
        print(ci, url.split('/')[2], ch[0], ch[-1], v0, v1, 'bad', bad, 'done', len(st['done']), flush=True)

with cf.ThreadPoolExecutor(th) as ex: list(ex.map(run_chunk, range(len(chunks))))
print('finished', len(st['done']), 'failed', len(st['failed']), 'resync', st['resync'], 'mism', st['mism'], 'chk', st['chk'], flush=True)
