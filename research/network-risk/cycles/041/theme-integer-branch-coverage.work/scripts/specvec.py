"""Second expected value that shares no code with Python's integer operators as this review uses them: the Ethereum
execution specification (ethereum/execution-specs v2.19.0 as fetched in cycle 40, Cancun fork) runs the battery
dispatcher bytecode on the vector file and the returned words are written one per line. The harness around
process_message is the one of cycles/040/theme-reference-outside-oracles.work/scripts/battery_local.py.
usage: specvec.py <vectors.txt> <out words.txt>"""
import sys, os, dataclasses
HERE = os.path.dirname(os.path.abspath(__file__)); C40 = os.path.join(HERE, '../../../040/theme-reference-outside-oracles.work')
sys.path.insert(0, os.path.join(HERE, '../../../../tools/opdiff')); sys.path.insert(0, os.path.join(C40, 'scripts'))
import battery
import specrun as S  # sets the import path of the specification and its two stand-ins for py_ecc precompiles
from ethereum_types.bytes import Bytes, Bytes20, Bytes32
from ethereum_types.numeric import U64, U256, Uint
from ethereum.forks.cancun import vm
from ethereum.forks.cancun.vm.interpreter import process_message
from ethereum.forks.cancun.state_tracker import BlockState, TransactionState
from ethereum.state import Account
from ethereum.state_mpt import State, set_account, store_code
from ethereum.forks.cancun.vm import Message
import ethereum
code = battery.dispatcher(); ADDR = 0xc0de5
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
    evm = process_message(Message(**{k: v for k, v in kw.items() if k in mfields}))
    if evm.error is not None: raise RuntimeError(repr(evm.error))
    return bytes(evm.output)
V = []
for l in open(sys.argv[1]):
    p = l.split()
    if len(p) >= 4 and p[0] in battery.ID: V.append((p[0], int(p[1], 16), int(p[2], 16), int(p[3], 16)))
    else: V.append(None)
out = ['-'] * len(V); idx = [i for i, v in enumerate(V) if v is not None]
for k in range(0, len(idx), 300):
    part = idx[k:k + 300]; ret = execute(battery.encode([V[i] for i in part]))
    assert len(ret) == 32 * len(part), len(ret)
    for q, i in enumerate(part): out[i] = hex(int.from_bytes(ret[32 * q:32 * q + 32], 'big'))
open(sys.argv[2], 'w').write('\n'.join(out) + '\n')
print('specification', ethereum.__version__, 'ran', len(idx), 'vectors')
