"""Which MULMOD and ADDMOD operand shapes do the fetched Ethereum tests execute at all?
Every old VM test and every state test case that pyevm.py can run is run with a stack trace, and the three operands of
each MULMOD and ADDMOD are classified. The question behind it: FullMath.mulDiv calls mulmod(a, b, 2^256-1) on every
call (src/libraries/FullMath.sol:24); do the outside tests ever use that modulus? Writes out/operand-census.json."""
import json, os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); sys.path.insert(0, HERE)
import statetests as T
OPD = T.OPD; evm = T.load_evm(os.path.join(OPD, 'pyevm.py')); MASK = (1 << 256) - 1
C = {'MULMOD': collections.Counter(), 'ADDMOD': collections.Counter()}; examples = {}
BYDIR = collections.Counter()
def classify(op, a, b, c, where):
    k = C[op]; k['executions'] += 1; BYDIR[where.split(' ')[0].rsplit('/', 1)[0] if '/' in where else 'old VM tests'] += 1
    full = a * b if op == 'MULMOD' else a + b
    if c == 0: k['modulus zero'] += 1
    if c == MASK:
        k['modulus 2^256-1'] += 1
        if full and full % c == 0: k['modulus 2^256-1 and nonzero multiple of it'] += 1; examples.setdefault(op + ' multiple', []).append(where)
        if full >> 256: k['modulus 2^256-1 and operation wider than 256 bits'] += 1; examples.setdefault(op + ' allones wide', []).append(where)
    if full >> 256: k['operation wider than 256 bits'] += 1
    if c >> 255: k['modulus with top bit set'] += 1
    if c >> 192 and not c >> 255: k['modulus of four limbs, top bit clear'] += 1
def scan(w, where):
    tr = w.trace
    for i, (d, pc, op, stk) in enumerate(tr):
        if op in (0x08, 0x09) and len(stk) >= 3: classify('ADDMOD' if op == 0x08 else 'MULMOD', stk[-1], stk[-2], stk[-3], where)
ran = 0
for r in json.load(open(os.path.join(W, 'out/fetch-legacy-vm.json'))):
    if r['http'] != 200: continue
    j = json.load(open(os.path.join(W, r['path']))); t = j[next(iter(j))]; ex = t['exec']
    codes = {int(a, 16): bytes.fromhex(acc['code'][2:]) for a, acc in t['pre'].items()}; me = int(ex['address'], 16); codes[me] = bytes.fromhex(ex['code'][2:])
    if 0x08 not in codes[me] and 0x09 not in codes[me]: continue
    w = evm.World(codes, {}); w.max_steps = 300000; w.trace = []; w.trace_stack = 3
    try: w.run(me, me, int(ex['caller'], 16), int(ex['value'], 16), bytes.fromhex(ex['data'][2:]), False, 0)
    except Exception: pass
    scan(w, 'oldVM ' + r['name']); ran += 1
idx = json.load(open(os.path.join(W, 'out/fetch-index.json')))
for r in idx:
    if r['http'] != 200 or r['kind'] != 'filled-legacy': continue
    j = json.load(open(os.path.join(W, r['path']))); t = j[next(iter(j))]; tx = t['transaction']
    if not tx.get('to'): continue
    if not any((b'\x08' in bytes.fromhex(acc['code'][2:]) or b'\x09' in bytes.fromhex(acc['code'][2:])) for acc in t['pre'].values()): continue
    for p in t['post'].get('Cancun', []):
        ix = p['indexes']; codes = {}; bal = {}; st = {}
        for a, acc in t['pre'].items():
            ai = T.addr(a); codes[ai] = bytes.fromhex(acc['code'][2:]); bal[ai] = T.num(acc['balance'])
            for k, v in acc.get('storage', {}).items(): st[(ai, T.num(k))] = T.num(v)
        w = evm.World(codes, bal); w.storage = st; w.max_steps = 200000; w.trace = []; w.trace_stack = 3
        try: w.call(T.addr(tx['sender']), T.addr(tx['to']), T.num(tx['value'][ix['value']]), bytes.fromhex(tx['data'][ix['data']][2:]), False, 0)
        except Exception: pass
        scan(w, f"{r['dir']}/{r['base']} d{ix['data']}"); ran += 1
out = {'executionsByDirectory': dict(BYDIR), 'runsScanned': ran, 'MULMOD': dict(C['MULMOD']), 'ADDMOD': dict(C['ADDMOD']), 'examples': {k: sorted(set(v))[:10] for k, v in examples.items()},
       'note': 'A code byte 0x08 or 0x09 anywhere in a contract selects the test for scanning; the counts are of executed instructions only.'}
json.dump(out, open(os.path.join(W, 'out', 'operand-census.json'), 'w'), indent=1); print(json.dumps(out, indent=1))
