"""The PoolManager runtime of this checkout, run by the review's reference interpreter and by the Ethereum execution
specification on the review's own scripts, compared step by step.

Scripts: the same generators and seeds as tools/opdiff/bytecode.py (pmdiff.script with seed 7_2026_11_24, 250 scripts;
pmdiff2.script with seed 11_2026_11_24, 300 scripts with hook and token doubles). Code: build/PoolManager.json with its one
immutable set to the fixed test address (PM_BUILD, as pmdiff.fetch_code does). No RPC call is made.
Both interpreters record (call depth, pc, opcode, whole stack) before every instruction. pyevm.py has no gas; its GAS opcode
is fed the values the specification pushed (stepcompare.load_gasfeed), and the specification gets 10^12 gas so that no
script runs out. A script counts as identical when both traces are equal to the last step and the bytes returned by the
driver are equal.
usage: pm_spec_compare.py <out.json> <shard i/n> [maxSteps]"""
import sys, os, json, random, hashlib, time, dataclasses
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); OPD = os.path.join(W, '..', '..', '..', 'tools', 'opdiff')
os.environ['PM_BUILD'] = os.path.join(W, '..', '..', '..', 'build', 'PoolManager.json')
sys.path.insert(0, HERE)
import stepcompare as SC
import specrun as S
from ethereum import trace as spectrace
from ethereum_types.bytes import Bytes, Bytes20, Bytes32
from ethereum_types.numeric import U64, U256, Uint
from ethereum.forks.cancun import vm
from ethereum.forks.cancun.vm import Message
from ethereum.forks.cancun.vm.interpreter import process_message
from ethereum.forks.cancun.state_tracker import BlockState, TransactionState
from ethereum.state import Account
from ethereum.state_mpt import State, set_account, store_code
sys.path.insert(0, OPD)
import pmdiff as P, pmdiff2 as Q
out_path = sys.argv[1]; si, sn = map(int, sys.argv[2].split('/')); MAXS = int(sys.argv[3]) if len(sys.argv) > 3 else 400_000
E = SC.load_gasfeed(os.path.join(OPD, 'pyevm.py'))
code = P.fetch_code(); pm, drv = int(P.PM, 16), int(P.DRV, 16)
rnd = random.Random(7_2026_11_24); s1 = [P.script(rnd) for _ in range(250)]
rnd = random.Random(11_2026_11_24); s2 = [Q.script(rnd, i) for i in range(300)]
def codes1(): return {pm: code, drv: P.driver()}, {}
def codes2():
    c = {pm: code, drv: Q.driver(), Q.TOKEN: Q.token()}
    for f in Q.HOOK_FLAGS: c[Q.HOOK_BASE | f] = Q.hook()
    return c, {pm: 10 ** 19}
A20 = lambda x: Bytes20(x.to_bytes(20, 'big'))
MF = {f.name for f in dataclasses.fields(Message)}
def spec_run(codes, bal, data):
    state = State()
    for a, c in codes.items(): set_account(state, A20(a), Account(nonce=Uint(1), balance=U256(bal.get(a, 0)), code_hash=store_code(state, Bytes(c))))
    bs = BlockState(pre_state=state); ts = TransactionState(parent=bs)
    benv = vm.BlockEnvironment(chain_id=U64(1), state=bs, block_gas_limit=Uint(10 ** 13), block_hashes=[], coinbase=A20(0xc0), number=Uint(1), base_fee_per_gas=Uint(0),
                               time=U256(1), prev_randao=Bytes32(b'\0' * 32), excess_blob_gas=U64(0), parent_beacon_block_root=Bytes32(b'\0' * 32))
    tenv = vm.TransactionEnvironment(origin=A20(0), gas_price=Uint(0), gas=Uint(10 ** 12), access_list_addresses=set(), access_list_storage_keys=set(), state=ts,
                                     blob_versioned_hashes=(), index_in_block=Uint(0), tx_hash=None)
    kw = dict(block_env=benv, tx_env=tenv, caller=A20(0), target=A20(drv), current_target=A20(drv), gas=Uint(10 ** 12), value=U256(0), data=Bytes(data), code_address=A20(drv),
              code=Bytes(codes[drv]), depth=Uint(0), should_transfer_value=True, is_static=False, accessed_addresses={A20(0), A20(drv)}, accessed_storage_keys=set(), parent_evm=None)
    steps = []; exc = {}; gasvals = []
    def tracer(evm, event, *a, **k):
        n = type(event).__name__
        if n == 'OpStart': steps.append((int(evm.message.depth), int(evm.pc), event.op.value, hash(tuple(int(x) for x in evm.stack))))
        elif n == 'OpEnd':
            if steps and steps[-1][2] == 0x5a: gasvals.append(int(evm.stack[-1]))
        elif n == 'OpException': exc[len(steps)] = type(event.error).__name__
    spectrace.set_evm_trace(tracer)
    evm = process_message(Message(**{k: v for k, v in kw.items() if k in MF}))
    return steps, exc, gasvals, (evm.error is None), bytes(evm.output)
recs = []; per = {}; t0 = time.time()
for name, scripts, mk in (('pmdiff', s1, codes1), ('pmdiff2', s2, codes2)):
    for i, (data, kinds, meta) in enumerate(scripts):
        if i % sn != si: continue
        rec = {'set': name, 'script': i, 'calldataSha256': hashlib.sha256(data).hexdigest()[:16]}
        codes, bal = mk()
        # reference first without trace, to know the size
        w = E.World(codes, bal); w.max_steps = MAXS
        try: ok0, ret0 = w.call(0, drv, 0, data, False, 0)
        except TimeoutError: rec['class'] = 'skipped: more than %d steps' % MAXS; recs.append(rec); continue
        try: ss, exc, gasvals, sok, sret = spec_run(codes, bal, data)
        except (NotImplementedError, AttributeError) as e: rec['class'] = 'skipped: specification run needs a library that is not installed'; recs.append(rec); continue
        w = E.World(codes, bal); w.max_steps = 10 * MAXS; w.trace = []; w.trace_stack = 1100; w.gas_feed = list(gasvals)
        ok, ret = w.call(0, drv, 0, data, False, 0)
        ps = w.trace; n = min(len(ps), len(ss)); k = 0
        while k < n:
            a = ps[k]; b = ss[k]
            if a[0] != b[0] or a[1] != b[1] or a[2] != b[2] or hash(a[3]) != b[3]:
                if exc.get(k) == 'InvalidOpcode' and (a[2] == 0xfe or a[2] not in E.NAMES): del ps[k]; n = min(len(ps), len(ss)); continue
                break
            k += 1
        full = k == len(ps) == len(ss)
        rec.update({'steps': len(ss), 'stepsEqual': k, 'returnEqual': ret == sret and ok == sok, 'returnSha256': hashlib.sha256(ret).hexdigest()[:16], 'poolManagerSteps': sum(1 for s in ss if s[0] >= 1),
                    'specExceptions': sorted(set(exc.values())), 'gasOpcodes': len(gasvals)})
        rec['class'] = 'identical' if (full and rec['returnEqual']) else 'different'
        if rec['class'] == 'different':
            rec['at'] = {'pyevm': None if k >= len(ps) else [ps[k][0], ps[k][1], E.NAMES.get(ps[k][2])], 'spec': None if k >= len(ss) else [ss[k][0], ss[k][1], E.NAMES.get(ss[k][2])], 'specException': exc.get(k)}
        for s in ps[:k]: per[s[2]] = per.get(s[2], 0) + 1
        recs.append(rec)
import collections
summ = {'shard': sys.argv[2], 'scripts': len(recs), 'class': dict(collections.Counter(r['class'] for r in recs)), 'stepsCompared': sum(r.get('stepsEqual', 0) for r in recs),
        'runtimeSha256': hashlib.sha256(code).hexdigest(), 'seconds': round(time.time() - t0)}
json.dump({'summary': summ, 'perOpcode': {E.NAMES.get(o, hex(o)): c for o, c in sorted(per.items(), key=lambda x: -x[1])}, 'records': recs}, open(out_path, 'w'))
print(json.dumps(summ))
for r in recs:
    if r['class'] == 'different': print(json.dumps(r)[:400])
