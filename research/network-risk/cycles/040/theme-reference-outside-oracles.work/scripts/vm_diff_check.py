"""The six old VM tests where pyevm.py differs from the expected result, run in the execution specification with the gas
the test gives (exec.gas), to see by observation why they differ. Cancun gas rules are used; memory expansion and the GAS
opcode have had the same rules since the tests were written. Writes out/vm-diff-check.json."""
import sys, os, json, dataclasses
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); sys.path.insert(0, HERE)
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
A20 = lambda x: Bytes20(int(x, 16).to_bytes(20, 'big')); MF = {f.name for f in dataclasses.fields(Message)}
recs = json.load(open(os.path.join(W, 'out/vmtests-pyevm.json')))['records']; idx = {(r['dir'], r['name']): r for r in json.load(open(os.path.join(W, 'out/fetch-legacy-vm.json'))) if r['http'] == 200}
out = []
for r in recs:
    if r['status'] != 'diff': continue
    t = json.load(open(os.path.join(W, idx[(r['dir'], r['file'])]['path']))); t = t[next(iter(t))]; ex = t['exec']
    state = State()
    for a, acc in t['pre'].items(): set_account(state, A20(a), Account(nonce=Uint(1), balance=U256(int(acc['balance'], 16)), code_hash=store_code(state, Bytes(bytes.fromhex(acc['code'][2:])))))
    me = A20(ex['address']); code = bytes.fromhex(ex['code'][2:]); gas = int(ex['gas'], 16)
    bs = BlockState(pre_state=state); ts = TransactionState(parent=bs)
    benv = vm.BlockEnvironment(chain_id=U64(1), state=bs, block_gas_limit=Uint(2 ** 63), block_hashes=[], coinbase=A20(t['env']['currentCoinbase']), number=Uint(1), base_fee_per_gas=Uint(0), time=U256(1000),
                               prev_randao=Bytes32(b'\0' * 32), excess_blob_gas=U64(0), parent_beacon_block_root=Bytes32(b'\0' * 32))
    tenv = vm.TransactionEnvironment(origin=A20(ex['origin']), gas_price=Uint(0), gas=Uint(gas), access_list_addresses=set(), access_list_storage_keys=set(), state=ts, blob_versioned_hashes=(), index_in_block=Uint(0), tx_hash=None)
    kw = dict(block_env=benv, tx_env=tenv, caller=A20(ex['caller']), target=me, current_target=me, gas=Uint(gas), value=U256(0), data=Bytes(bytes.fromhex(ex['data'][2:])), code_address=me, code=Bytes(code), depth=Uint(0),
              should_transfer_value=False, is_static=False, accessed_addresses={me, A20(ex['caller'])}, accessed_storage_keys=set(), parent_evm=None)
    ops = []; exc = []
    def tracer(evm, event, *a, **k):
        n = type(event).__name__
        if n == 'OpStart': ops.append(event.op.name)
        elif n == 'OpException': exc.append((type(event.error).__name__, ops[-1] if ops else None))
    spectrace.set_evm_trace(tracer)
    evm = process_message(Message(**{k: v for k, v in kw.items() if k in MF}))
    out.append({'test': r['dir'] + '/' + r['file'], 'gasGiven': gas, 'testExpectsFailure': 'post' not in t, 'specificationError': exc[-1][0] if exc else None, 'atOpcode': exc[-1][1] if exc else None, 'executesGAS': 'GAS' in ops,
                'pyevmDifference': r['diffs'][0]})
    print(out[-1])
json.dump(out, open(os.path.join(W, 'out', 'vm-diff-check.json'), 'w'), indent=1)
