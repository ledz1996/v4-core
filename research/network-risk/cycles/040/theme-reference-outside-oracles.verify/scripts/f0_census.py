"""Finding 0 fact check by another route: which MULMOD operands do the Ethereum project's
tests execute? The test files are downloaded here (URL list taken from the researcher's
fetch index, used only as a list of names), every test whose code holds a MULMOD is
executed by a go-ethereum node with debug_traceCall under state overrides, and the
operands are read from the node's stack at each MULMOD step. Fillers are scanned as text.
Usage: python3 f0_census.py <out.json>"""
import json, os, sys, re, hashlib, subprocess, time, concurrent.futures as cf
from rpclib import rpc, build, head
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, '..', '..', 'theme-reference-outside-oracles.work', 'out')
DL = os.path.join(HERE, '..', 'dl', 'census')
GETH = 'https://docs-demo.quiknode.pro'
M = (1 << 256) - 1


def fetch(url):
    path = os.path.join(DL, hashlib.sha256(url.encode()).hexdigest()[:24])
    if not os.path.exists(path):
        r = subprocess.run(['curl', '-s', '-m', '90', '-o', path, '-w', '%{http_code}', url], capture_output=True, text=True)
        if r.stdout.strip() != '200':
            if os.path.exists(path): os.remove(path)
            return None
    return path


def has_op(code, target=(0x08, 0x09)):
    i = 0; n = len(code)
    while i < n:
        op = code[i]
        if op in target: return True
        i += op - 0x5e if 0x60 <= op <= 0x7f else 1
    return False


def hx(s): return bytes.fromhex(s[2:] if s.startswith('0x') else s)
def q(x): return hex(int(x, 16)) if isinstance(x, str) else hex(x)


def trace(tx, pre, blk):
    ov = {}
    for a, acc in pre.items():
        o = {'code': acc.get('code', '0x') or '0x', 'balance': q(acc.get('balance', '0x0')), 'state': {'0x%064x' % int(k, 16): '0x%064x' % int(v, 16) for k, v in (acc.get('storage') or {}).items()}}
        ov[a] = o
    r = rpc(GETH, 'debug_traceCall', [tx, hex(blk), {'stateOverrides': ov, 'disableStorage': True}], timeout=240)
    if 'error' in r: return None, str(r['error'])[:200]
    out = []
    for l in r['result']['structLogs']:
        if l['op'] in ('MULMOD', 'ADDMOD'):
            st = l.get('stack') or []
            if len(st) >= 3: out.append((l['op'], int(st[-1], 16), int(st[-2], 16), int(st[-3], 16)))
    return out, None


def main(out):
    os.makedirs(DL, exist_ok=True)
    blk, bh, _ = head(GETH); gb = build(GETH)
    legacy = [e for e in json.load(open(os.path.join(WORK, 'fetch-legacy-vm.json'))) if e['http'] == 200]
    index = json.load(open(os.path.join(WORK, 'fetch-index.json')))
    rep = {'geth': gb, 'block': blk, 'blockHash': bh, 'oldVmTests': {}, 'stateTests': {}, 'fillerScan': {}}
    ops = []
    # A. old VM tests
    with cf.ThreadPoolExecutor(8) as ex: paths = list(ex.map(lambda e: fetch(e['url']), legacy))
    got = 0; with_op = 0; errs = []
    for e, pth in zip(legacy, paths):
        if not pth: continue
        got += 1
        for name, t in json.load(open(pth)).items():
            x = t['exec']
            if not has_op(hx(x['code'])): continue
            with_op += 1
            pre = {a: dict(acc) for a, acc in t['pre'].items()}
            pre.setdefault(x['address'], {})['code'] = x['code']
            pre.setdefault(x['caller'], {'code': '0x'})['balance'] = hex(10 ** 30)
            tx = {'from': x['caller'], 'to': x['address'], 'data': x['data'], 'value': q(x['value']), 'gas': q(x['gas'])}
            res, err = trace(tx, pre, blk)
            if err: errs.append((name, err)); continue
            ops += [('old:' + name,) + o for o in res]
            time.sleep(0.15)
    rep['oldVmTests'] = {'listed': len(legacy), 'downloaded': got, 'withMulmodOrAddmodInCode': with_op, 'errors': errs[:10], 'errorCount': len(errs)}
    # B. filled state tests of the directories where the opcode occurs
    filled = [e for e in index if e['kind'] == 'filled-legacy' and e['http'] == 200]
    with cf.ThreadPoolExecutor(8) as ex: paths = list(ex.map(lambda e: fetch(e['url']), filled))
    files = 0; cases = 0; errs = []; dirs = {}
    for e, pth in zip(filled, paths):
        if not pth: continue
        try: doc = json.load(open(pth))
        except Exception: continue  # noqa
        files += 1
        for name, t in doc.items():
            if not any(has_op(hx(acc.get('code', '0x') or '0x')) for acc in t['pre'].values()): continue
            tr = t['transaction']
            if not tr.get('to'): continue
            sender = tr.get('sender')
            combos = set()
            for fork, posts in t['post'].items():
                for pst in posts: combos.add((pst['indexes']['data'], pst['indexes']['gas'], pst['indexes']['value']))
            for d, g, v in sorted(combos):
                pre = {a: dict(acc) for a, acc in t['pre'].items()}
                if sender: pre.setdefault(sender, {'code': '0x'})['balance'] = hex(10 ** 30)
                tx = {'to': tr['to'], 'data': tr['data'][d], 'value': q(tr['value'][v]), 'gas': q(tr['gasLimit'][g])}
                if sender: tx['from'] = sender
                res, err = trace(tx, pre, blk)
                if err: errs.append((name, err)); continue
                cases += 1; dirs[e['dir']] = dirs.get(e['dir'], 0) + len([o for o in res if o[0] == 'MULMOD'])
                ops += [('state:' + e['dir'] + '/' + name + ':%d' % d,) + o for o in res]
                time.sleep(0.15)
    rep['stateTests'] = {'filledFilesRead': files, 'casesTraced': cases, 'mulmodExecutionsByDirectory': dirs, 'errors': errs[:10], 'errorCount': len(errs)}
    for opn in ('MULMOD', 'ADDMOD'):
        sel = [o for o in ops if o[1] == opn]
        rep[opn] = {'executions': len(sel), 'modulusAllOnes': sum(1 for o in sel if o[4] == M), 'modulusZero': sum(1 for o in sel if o[4] == 0),
                    'modulusTopBitSet': sum(1 for o in sel if o[4] >> 255), 'productOrSumWiderThan256Bits': sum(1 for o in sel if (o[2] * o[3] if opn == 'MULMOD' else o[2] + o[3]) > M),
                    'distinctModuli': sorted({hex(o[4]) for o in sel})[:60], 'testsWithModulusAllOnes': sorted({o[0] for o in sel if o[4] == M})[:20]}
    # C. text scan of fillers
    fillers = [e for e in index if e['kind'].startswith('filler') and e['http'] == 200]
    with cf.ThreadPoolExecutor(8) as ex: paths = list(ex.map(lambda e: fetch(e['url']), fillers))
    hits = {}; n = 0
    for e, pth in zip(fillers, paths):
        if not pth: continue
        n += 1; txt = open(pth, errors='replace').read()
        m = re.findall(r'(?i)\(\s*mulmod\b[^\n]*', txt)
        if m: hits[e['url'].split('/')[-1] + ' [' + e['kind'] + ']'] = m[:40]
    rep['fillerScan'] = {'fillersRead': n, 'fillersWithMulmodText': len(hits), 'lines': hits}
    json.dump(rep, open(out, 'w'), indent=1)
    print(json.dumps({k: rep[k] for k in ('oldVmTests', 'stateTests')}), json.dumps({k: {kk: vv for kk, vv in rep[k].items() if kk != 'distinctModuli'} for k in ('MULMOD', 'ADDMOD')}), rep['MULMOD']['distinctModuli'], 'fillers', n, len(hits))


if __name__ == '__main__':
    main(sys.argv[1])
