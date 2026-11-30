"""The MULMOD and ADDMOD operand census of operand_census.py repeated with the execution specification as the interpreter,
for the state tests (the old VM tests have no transaction and are not run here). Shares no interpreter code with the first census.
Writes out/operand-census-spec.json."""
import sys, os, json, collections
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); sys.path.insert(0, HERE)
import specrun as S
from ethereum import trace as spectrace
MASK = (1 << 256) - 1
C = {'MULMOD': collections.Counter(), 'ADDMOD': collections.Counter()}; ran = 0
def tracer(evm, event, *a, **k):
    if type(event).__name__ != 'OpStart' or event.op.value not in (0x08, 0x09) or len(evm.stack) < 3: return
    op = 'ADDMOD' if event.op.value == 0x08 else 'MULMOD'; x, y, c = int(evm.stack[-1]), int(evm.stack[-2]), int(evm.stack[-3]); k = C[op]; k['executions'] += 1
    full = x * y if op == 'MULMOD' else x + y
    if c == 0: k['modulus zero'] += 1
    if c == MASK:
        k['modulus 2^256-1'] += 1
        if full and full % c == 0: k['modulus 2^256-1 and nonzero multiple of it'] += 1
    if full >> 256: k['operation wider than 256 bits'] += 1
    if c >> 255: k['modulus with top bit set'] += 1
WITH = set(json.load(open(os.path.join(W, 'out', 'operand-census.json')))['executionsByDirectory'])
orig = spectrace.set_evm_trace; S.spectrace.set_evm_trace = lambda _t: orig(tracer)
for r in json.load(open(os.path.join(W, 'out/fetch-index.json'))):
    if r['http'] != 200 or r['kind'] != 'filled-legacy': continue
    j = json.load(open(os.path.join(W, r['path']))); t = j[next(iter(j))]
    if not t['transaction'].get('to'): continue
    if not any((b'\x08' in bytes.fromhex(acc['code'][2:]) or b'\x09' in bytes.fromhex(acc['code'][2:])) for acc in t['pre'].values()): continue
    if r['dir'] not in WITH: continue   # directories in which the first census (operand-census.json, executionsByDirectory) saw no MULMOD or ADDMOD execution are not rerun
    for p in t['post'].get('Cancun', []):
        if p.get('expectException'): continue
        try: S.run_case(t, p); ran += 1
        except Exception: pass
out = {'casesRun': ran, 'MULMOD': dict(C['MULMOD']), 'ADDMOD': dict(C['ADDMOD'])}
json.dump(out, open(os.path.join(W, 'out', 'operand-census-spec.json'), 'w'), indent=1); print(json.dumps(out))
