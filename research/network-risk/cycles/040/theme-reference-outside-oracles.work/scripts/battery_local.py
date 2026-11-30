"""The review's own opcode battery (tools/opdiff/battery.py and targeted.py: dispatcher bytecode, vectors and expected
words, all unchanged) executed in a local interpreter instead of on a network.
  --engine pyevm [--evm copy.py]   run the dispatcher in pyevm.py or in a fault-planted copy; tells whether the battery
                                   would notice that fault if a network had it
  --engine spec                    run the dispatcher in the Ethereum execution specification (Cancun); tells whether the
                                   battery's expected words, which come from evm.py, are what the specification computes
No RPC call is made. Output: counts and the first mismatches."""
import sys, os, json, argparse, importlib.util, hashlib, time
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); OPD = os.path.join(W, '..', '..', '..', 'tools', 'opdiff')
sys.path.insert(0, OPD)
ap = argparse.ArgumentParser(); ap.add_argument('--engine', default='pyevm'); ap.add_argument('--evm', default=os.path.join(OPD, 'pyevm.py')); ap.add_argument('--out', required=True)
ap.add_argument('--set', default='both'); ap.add_argument('--shard', default='0/1'); ap.add_argument('--stop-at', type=int, default=0, help='stop after this many mismatches (0: never)')
ap.add_argument('--break-ref', default=None, help='plant a fault in the reference function of this opcode in evm.py REF (in memory only) before the comparison')
a = ap.parse_args()
import battery, targeted, evm as _evm
if a.break_ref:
    Mk = _evm.MASK; sg = _evm.s
    WRONG = {'MULMOD': lambda x, y, z: ((x * y) & Mk) % z if z else 0, 'SAR': lambda x, y, z: y >> x if x < 256 else 0, 'SIGNEXTEND': lambda x, y, z: _evm.ref_signextend(x + 1, y),
             'SDIV': lambda x, y, z: ((sg(x) // sg(y)) & Mk) if y else 0, 'SMOD': lambda x, y, z: ((sg(x) % sg(y)) & Mk) if y else 0, 'BYTE': lambda x, y, z: (y >> (8 * x)) & 0xff if x < 32 else 0,
             'ADDMOD': lambda x, y, z: ((x + y) & Mk) % z if z else 0, 'SHL': lambda x, y, z: (y << (x % 256)) & Mk, 'SHR': lambda x, y, z: y >> (x % 256), 'SLT': lambda x, y, z: int(x < y),
             'DIV': lambda x, y, z: x // y if y else Mk, 'MULMOD_ALLONES': lambda x, y, z: ((Mk if (z == Mk and x * y and (x * y) % z == 0) else (x * y) % z) if z else 0), 'EXP': lambda x, y, z: pow(x, y & ((1 << 64) - 1), 1 << 256)}
    battery.REF[a.break_ref.split('_')[0]] = WRONG[a.break_ref]; assert _evm.REF is battery.REF
V = []
if a.set in ('both', 'battery'): V += [('battery',) + tuple(v) for v in battery.vectors()]
if a.set in ('both', 'targeted'): V += [('targeted',) + tuple(v) for v in targeted.vectors()]
total = len(V); si, sn = map(int, a.shard.split('/'))
code = battery.dispatcher(); ADDR = 0xc0de5; SIZE = 600
if a.engine == 'pyevm':
    spec = importlib.util.spec_from_file_location('pyevm_under_test', a.evm); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
    def execute(data):
        w = E.World({ADDR: code}); ok, ret = w.call(0xabc, ADDR, 0, data, False, 0); return ret if ok else b''
else:
    sys.path.insert(0, HERE)
    import specrun as S
    from ethereum_types.bytes import Bytes, Bytes20, Bytes32
    from ethereum_types.numeric import U64, U256, Uint
    from ethereum.forks.cancun import vm
    from ethereum.forks.cancun.vm.interpreter import process_message
    from ethereum.forks.cancun.state_tracker import BlockState, TransactionState
    from ethereum.state import Account
    from ethereum.state_mpt import State, set_account, store_code
    from ethereum.forks.cancun.vm import Message
    import dataclasses
    state = State(); target = Bytes20(ADDR.to_bytes(20, 'big')); sender = Bytes20((0xabc).to_bytes(20, 'big'))
    set_account(state, target, Account(nonce=Uint(1), balance=U256(0), code_hash=store_code(state, Bytes(code))))
    set_account(state, sender, Account(nonce=Uint(0), balance=U256(10 ** 30), code_hash=store_code(state, Bytes(b''))))
    mfields = {f.name for f in dataclasses.fields(Message)}
    def execute(data):
        bs = BlockState(pre_state=state); ts = TransactionState(parent=bs)
        benv = vm.BlockEnvironment(chain_id=U64(1), state=bs, block_gas_limit=Uint(10 ** 12), block_hashes=[], coinbase=Bytes20(b'\0' * 20), number=Uint(1), base_fee_per_gas=Uint(0),
                                   time=U256(1), prev_randao=Bytes32(b'\0' * 32), excess_blob_gas=U64(0), parent_beacon_block_root=Bytes32(b'\0' * 32))
        tenv = vm.TransactionEnvironment(origin=sender, gas_price=Uint(0), gas=Uint(10 ** 11), access_list_addresses=set(), access_list_storage_keys=set(), state=ts,
                                         blob_versioned_hashes=(), index_in_block=Uint(0), tx_hash=None)
        kw = dict(block_env=benv, tx_env=tenv, caller=sender, target=target, current_target=target, gas=Uint(10 ** 11), value=U256(0), data=Bytes(data), code_address=target,
                  code=Bytes(code), depth=Uint(0), should_transfer_value=True, is_static=False, accessed_addresses={sender, target}, accessed_storage_keys=set(), parent_evm=None)
        evm = process_message(Message(**{k: v for k, v in kw.items() if k in mfields}))  # returns the frame, whose output is the RETURN data
        if evm.error is not None: return b''
        return bytes(evm.output)
bad = []; done = 0; t0 = time.time(); perop = {}
for bi, i in enumerate(range(0, total, SIZE)):
    if bi % sn != si: continue
    chunk = V[i:i + SIZE]; batch = [c[1:] for c in chunk]; data = battery.encode(batch)
    res = execute(data); exp = battery.expected(batch, data)
    if len(res) != 32 * len(batch):
        bad.append({'batchAt': i, 'error': f'short answer {len(res)} bytes'}); done += len(batch); continue
    for k, (c, e) in enumerate(zip(chunk, exp)):
        got = int.from_bytes(res[32 * k:32 * k + 32], 'big'); perop[c[1]] = perop.get(c[1], 0) + 1
        if got != e: bad.append({'set': c[0], 'op': c[1], 'a': hex(c[2]), 'b': hex(c[3]), 'c': hex(c[4]), 'got': hex(got), 'want': hex(e)})
    done += len(batch)
    if a.stop_at and len(bad) >= a.stop_at: break
import collections
out = {'engine': a.engine, 'evm': os.path.relpath(a.evm, W) if a.engine == 'pyevm' else None, 'vectorsInSets': total, 'vectorsRun': done, 'mismatches': len(bad),
       'mismatchByOp': dict(collections.Counter(b.get('op', 'batch') for b in bad)), 'perOp': perop, 'first': bad[:40], 'seconds': round(time.time() - t0, 1),
       'dispatcherSha256': hashlib.sha256(code).hexdigest(), 'shard': a.shard, 'brokenRef': a.break_ref, 'stoppedEarly': bool(a.stop_at and len(bad) >= a.stop_at)}
json.dump(out, open(a.out, 'w'), indent=1); print(json.dumps({k: v for k, v in out.items() if k not in ('first', 'perOp')}))
