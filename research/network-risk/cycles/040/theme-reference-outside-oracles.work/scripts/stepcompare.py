"""Step by step comparison of pyevm.py (or a copy named with --evm) with the Ethereum execution specification on
the filled state tests. For one test file, every Cancun case is run in both with a trace of
(call depth, pc, opcode, whole stack) taken before each instruction. The traces are compared in order.
An instruction counts as checked when the step after it is still equal in both traces: the specification saw
the same stack before it and produced the same stack, the same next pc and the same frame after it.
The specification run is used only when its state root equals the hash stored in the filled test.

Per case the output gives the number of equal steps, the class of the first difference (see triage.py) and whether
the final storage of every account is equal. Per opcode it gives the number of checked executions."""
import sys, os, json, argparse
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); OPD = os.path.join(W, '..', '..', '..', 'tools', 'opdiff')
sys.path.insert(0, HERE)
import specrun as S
from ethereum import trace as spectrace
sys.path.insert(0, OPD)
import statetests as T
LD = {'Cancun/stEIP1153_transientStorage': 'Cancun/stEIP1153-transientStorage', 'Cancun/stEIP5656_MCOPY': 'Cancun/stEIP5656-MCOPY', 'Shanghai/stEIP3855_push0': 'Shanghai/stEIP3855-push0'}


def spec_trace(t, p):
    steps = []; exc = {}; pre = {}; gasvals = []
    def tracer(evm, event, *a, **k):
        n = type(event).__name__
        if n == 'OpStart': steps.append((int(evm.message.depth), int(evm.pc), event.op.value, hash(tuple(int(x) for x in evm.stack))))
        elif n == 'OpEnd':
            if steps and steps[-1][2] == 0x5a: gasvals.append(int(evm.stack[-1]))  # what GAS pushed, in order of execution
        elif n == 'OpException': exc[len(steps)] = type(event.error).__name__
        elif n == 'PrecompileStart': pre[len(steps)] = bytes(event.address).hex()
    orig = spectrace.set_evm_trace
    spectrace.set_evm_trace = lambda _t: orig(tracer)
    try: out = S.run_case(t, p)
    finally: spectrace.set_evm_trace = orig
    return steps, exc, pre, out, gasvals


def compare_case(evm, t, p, max_steps=500_000):
    ix = p['indexes']; d, g, v = ix['data'], ix['gas'], ix['value']; tx = t['transaction']
    rec = {'d': d, 'g': g, 'v': v}
    if p.get('expectException'): return {**rec, 'class': 'skip', 'why': 'transaction is invalid by design'}, {}
    if not tx.get('to'): return {**rec, 'class': 'skip', 'why': 'contract creation transaction'}, {}
    try: ss, exc, pre, so, gasvals = spec_trace(t, p)
    except NotImplementedError as e: return {**rec, 'class': 'skip', 'why': 'specification run needs a library that is not installed: ' + str(e)[:80]}, {}
    except Exception as e: return {**rec, 'class': 'skip', 'why': f'specification run failed: {type(e).__name__}: {e}'[:160]}, {}
    if not so['rootMatches']: return {**rec, 'class': 'skip', 'why': 'state root of the specification run differs from the filled test'}, {}
    codes = {}; bal = {}; st = {}
    for ad, acc in t['pre'].items():
        ai = T.addr(ad); codes[ai] = bytes.fromhex(acc['code'][2:]); bal[ai] = T.num(acc['balance'])
        for k, val in acc.get('storage', {}).items(): st[(ai, T.num(k))] = T.num(val)
    w = evm.World(codes, bal); w.storage = st; w.max_steps = max_steps; w.trace = []; w.trace_stack = 1100; w.gas_feed = list(gasvals) if GASFEED else None
    stop = None
    try: w.call(T.addr(tx['sender']), T.addr(tx['to']), T.num(tx['value'][v]), bytes.fromhex(tx['data'][d][2:]), False, 0)
    except NotImplementedError as e: stop = 'unsupported: ' + str(e).split(' at pc')[0]
    except TimeoutError: stop = 'step limit'
    except RecursionError: stop = 'python recursion limit'
    ps = w.trace; i = 0; invalid_seen = 0
    while i < min(len(ps), len(ss)) or (i < len(ps) and i == len(ss)):
        a = ps[i]; b = ss[i] if i < len(ss) else None
        if b is None or a[0] != b[0] or a[1] != b[1] or a[2] != b[2] or hash(a[3]) != b[3]:
            # pyevm.py records a step for an undefined or INVALID opcode before it halts; the specification raises InvalidOpcode
            # while decoding and records no step. That entry is a difference of trace format only, so it is dropped and counted.
            if SKIP_INVALID and exc.get(i) == 'InvalidOpcode' and (a[2] == 0xfe or a[2] not in evm.NAMES):
                del ps[i]; invalid_seen += 1; continue
            break
        i += 1
    rec_invalid = invalid_seen
    got = {}
    for (a, k), val in w.storage.items():
        if val: got.setdefault(f'{a:040x}', {})[hex(k)] = hex(val)
    rec.update({'stepsEqual': i, 'pyevmSteps': len(ps), 'specSteps': len(ss), 'storageEqual': stop is None and got == so['storage']})
    full = i == len(ps) == len(ss)
    checked = i if (full and rec['storageEqual']) else max(0, i - 1)
    per = {}
    for k in range(checked): per[ps[k][2]] = per.get(ps[k][2], 0) + 1
    if rec_invalid and (full or i > 0): per[0xfe] = per.get(0xfe, 0) + rec_invalid; rec['invalidOpcodeHaltsAligned'] = rec_invalid
    if full and stop is None: rec['class'] = 'identical' if rec['storageEqual'] else 'no-trace-difference-but-storage-differs'
    else:
        prev = ss[i - 1] if i else None; name = evm.NAMES.get(prev[2], hex(prev[2])) if prev else None
        rec['lastCommonOp'] = name
        if i == len(ps) and stop: rec['class'] = 'pyevm-stopped'; rec['why'] = stop
        elif exc.get(i) == 'OutOfGasError': rec['class'] = 'spec-out-of-gas'
        elif name == 'GAS': rec['class'] = 'gas-opcode'
        else:
            rec['class'] = 'other'; rec['specExceptionHere'] = exc.get(i); rec['precompileHere'] = pre.get(i)
            rec['pyevmNext'] = None if i >= len(ps) else {'depth': ps[i][0], 'pc': ps[i][1], 'op': evm.NAMES.get(ps[i][2], hex(ps[i][2])), 'stackTop': [hex(x) for x in ps[i][3][-4:]]}
            rec['specNext'] = None if i >= len(ss) else {'depth': ss[i][0], 'pc': ss[i][1], 'op': evm.NAMES.get(ss[i][2], hex(ss[i][2]))}
            rec['pyevmStop'] = stop
    return rec, per


GASFEED = False
SKIP_INVALID = True
GAS_OLD = "elif op == 0x5a: st.append(10 ** 9)"
GAS_NEW = "elif op == 0x5a: st.append(self.gas_feed.pop(0) if getattr(self, 'gas_feed', None) else 10 ** 9)"


def load_gasfeed(path):
    """The interpreter under test with one line changed in memory: GAS pushes the value the specification pushed at the same
    point of the run instead of the constant 10**9. Nothing else differs, so every instruction after a GAS can still be compared."""
    import types
    src = open(path).read(); assert src.count(GAS_OLD) == 1
    m = types.ModuleType('pyevm_gasfeed'); m.__file__ = path
    exec(compile(src.replace(GAS_OLD, GAS_NEW), path, 'exec'), m.__dict__); return m


def main():
    global GASFEED
    ap = argparse.ArgumentParser(); ap.add_argument('--exact', required=True); ap.add_argument('--out', required=True); ap.add_argument('--evm', default=os.path.join(OPD, 'pyevm.py'))
    ap.add_argument('--gasfeed', action='store_true')
    a = ap.parse_args(); GASFEED = a.gasfeed; evm = load_gasfeed(a.evm) if a.gasfeed else T.load_evm(a.evm); d, b = a.exact.rsplit('/', 1)
    filled = json.load(open(os.path.join(W, 'dl/legacytests/filled', LD.get(d, d), b + '.json'))); t = filled[next(iter(filled))]
    recs = []; per = {}
    for p in t['post'].get('Cancun', []):
        rec, pp = compare_case(evm, t, p); rec['dir'] = d; rec['file'] = b; recs.append(rec)
        for k, n in pp.items(): per[k] = per.get(k, 0) + n
        if rec['class'] == 'identical':
            for k in pp: per[f'cases:{k}'] = per.get(f'cases:{k}', 0) + 1
    json.dump({'records': recs, 'perOpcode': {str(k): n for k, n in per.items()}}, open(a.out, 'w'))


if __name__ == '__main__':
    import threading
    threading.stack_size(1024 * 1024 * 1024); th = threading.Thread(target=main); th.start(); th.join()
