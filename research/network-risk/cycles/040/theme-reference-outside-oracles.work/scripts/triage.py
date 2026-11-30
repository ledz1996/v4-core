"""Attribute each difference between pyevm.py and the test authors' expected storage to its first cause.
For one (file, data, gas, value) case both interpreters are run with a step trace of (depth, pc, opcode, stack):
pyevm.py through its own trace switch and the Ethereum execution specification through its trace hook.
The traces are compared step by step. The first step that differs decides the class:
  spec-out-of-gas   the specification raised OutOfGasError on the step before; pyevm.py has no gas and went on
  gas-opcode        the step before was GAS, which pushes a constant in pyevm.py
  precompile-gas    the step before was a call to a precompile that ran out of gas in the specification
  memory-cap        pyevm.py halted with 'memory too large' (its 16 MiB cap) where the specification went on
  other             none of these: a difference in semantics, to be read by hand
A case whose traces are identical to the end but whose storage differs is reported as 'no-trace-difference'."""
import sys, os, json, argparse, importlib.util, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); OPD = os.path.join(W, '..', '..', '..', 'tools', 'opdiff')
sys.path.insert(0, HERE)
import specrun as S
from ethereum import trace as spectrace
from ethereum.forks.cancun import fork, vm
sys.path.insert(0, OPD)
import statetests as T


def spec_trace(t, p):
    steps = []; exc = {}; pre = {}
    def tracer(evm, event, *a, **k):
        n = type(event).__name__
        if n == 'OpStart': steps.append((int(evm.message.depth), int(evm.pc), event.op.value, tuple(int(x) for x in evm.stack)))
        elif n == 'OpException': exc[len(steps)] = type(event.error).__name__
        elif n == 'PrecompileStart': pre[len(steps)] = bytes(event.address).hex()
    orig = spectrace.set_evm_trace
    S.spectrace.set_evm_trace = lambda _t: orig(tracer)
    try: out = S.run_case(t, p)
    finally: S.spectrace.set_evm_trace = orig
    return steps, exc, pre, out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--results', required=True); ap.add_argument('--out', required=True); ap.add_argument('--evm', default=os.path.join(OPD, 'pyevm.py'))
    a = ap.parse_args(); evm = T.load_evm(a.evm)
    D = [r for r in json.load(open(a.results))['records'] if r['status'] == 'diff']
    out = []
    for r in D:
        ld = {'Cancun/stEIP1153_transientStorage': 'Cancun/stEIP1153-transientStorage', 'Cancun/stEIP5656_MCOPY': 'Cancun/stEIP5656-MCOPY', 'Shanghai/stEIP3855_push0': 'Shanghai/stEIP3855-push0'}.get(r['dir'], r['dir'])
        filled = json.load(open(os.path.join(W, 'dl/legacytests/filled', ld, r['file'] + '.json'))); t = filled[next(iter(filled))]
        p = next(q for q in t['post']['Cancun'] if (q['indexes']['data'], q['indexes']['gas'], q['indexes']['value']) == (r['d'], r['g'], r['v']))
        rec = {k: r[k] for k in ('dir', 'file', 'd', 'g', 'v', 'label')}; rec['fillerDiffs'] = r['diffs'][:3]
        try:
            ss, exc, pre, so = spec_trace(t, p)
        except Exception as e:
            rec['class'] = 'spec-run-failed'; rec['why'] = f'{type(e).__name__}: {e}'[:200]; out.append(rec); continue
        rec['specRootEqualsFixture'] = so['rootMatches']
        # pyevm with trace
        tx = t['transaction']; codes = {}; bal = {}; st = {}
        for ad, acc in t['pre'].items():
            ai = T.addr(ad); codes[ai] = bytes.fromhex(acc['code'][2:]); bal[ai] = T.num(acc['balance'])
            for k, v in acc.get('storage', {}).items(): st[(ai, T.num(k))] = T.num(v)
        w = evm.World(codes, bal); w.storage = st; w.max_steps = 500_000; w.trace = []; w.trace_stack = 1100
        halt = None
        try: w.call(T.addr(tx['sender']), T.addr(tx['to']), T.num(tx['value'][r['v']]), bytes.fromhex(tx['data'][r['d']][2:]), False, 0)
        except Exception as e: halt = f'{type(e).__name__}: {e}'
        ps = [(d, pc, op, stk) for d, pc, op, stk in w.trace]
        i = 0; n = min(len(ps), len(ss))
        while i < n and ps[i] == ss[i]: i += 1
        rec['stepsEqual'] = i; rec['pyevmSteps'] = len(ps); rec['specSteps'] = len(ss); rec['specExceptions'] = sorted(set(exc.values()))
        if i == len(ps) == len(ss): rec['class'] = 'no-trace-difference'
        else:
            prev = ss[i - 1] if i else None
            name = evm.NAMES.get(prev[2], hex(prev[2])) if prev else None
            rec['lastCommonStep'] = {'depth': prev[0], 'pc': prev[1], 'op': name} if prev else None
            if i in exc and exc[i] == 'OutOfGasError': rec['class'] = 'spec-out-of-gas'
            elif i in exc: rec['class'] = 'other'; rec['specExceptionHere'] = exc[i]
            elif name == 'GAS': rec['class'] = 'gas-opcode'
            elif i in pre and any(k > i for k in []) : rec['class'] = 'precompile-gas'
            elif i < len(ps) and i < len(ss) and name in ('CALL', 'STATICCALL', 'DELEGATECALL') and ps[i][0] == ss[i][0] == prev[0] and ps[i][1] == ss[i][1] and ps[i][3][:-1] == ss[i][3][:-1] and ps[i][3][-1:] == (1,) and ss[i][3][-1:] == (0,):
                # same next pc in the same frame, stacks equal except the success flag: the callee had no steps, so it is a precompile or an empty account
                rec['class'] = 'precompile-gas' if (i in pre or (i - 0) in pre) else 'call-flag-differs'
                rec['precompile'] = pre.get(i)
            else: rec['class'] = 'other'
            if rec['class'] in ('other', 'call-flag-differs'):
                rec['pyevmNext'] = None if i >= len(ps) else {'depth': ps[i][0], 'pc': ps[i][1], 'op': evm.NAMES.get(ps[i][2], hex(ps[i][2])), 'stackTop': [hex(x) for x in ps[i][3][-4:]]}
                rec['specNext'] = None if i >= len(ss) else {'depth': ss[i][0], 'pc': ss[i][1], 'op': evm.NAMES.get(ss[i][2], hex(ss[i][2])), 'stackTop': [hex(x) for x in ss[i][3][-4:]]}
                rec['pyevmHalt'] = halt
        out.append(rec)
    import collections
    summ = dict(collections.Counter(r['class'] for r in out))
    json.dump({'summary': summ, 'records': out}, open(a.out, 'w'), indent=1); print(json.dumps(summ))
    for r in out:
        if r['class'] not in ('spec-out-of-gas', 'gas-opcode'): print(json.dumps({k: v for k, v in r.items() if k != 'fillerDiffs'})[:600])


if __name__ == '__main__':
    import threading
    threading.stack_size(1024 * 1024 * 1024); th = threading.Thread(target=main); th.start(); th.join()
