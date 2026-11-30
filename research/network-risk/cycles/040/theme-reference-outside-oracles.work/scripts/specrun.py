"""Second judge for the state tests: the Ethereum project's Python execution specification (ethereum/execution-specs,
branch master as fetched, package version read from ethereum/__init__.py), Cancun fork, run on the same filled tests.
For every (data, gas, value) case it applies the transaction with the specification's own process_transaction,
computes the state root with the specification's own trie, and compares that root with the "hash" the Ethereum
project stored in the filled test. A match ties this run to the reference tests. It also records the storage of
every account, the set of opcodes executed, and which exceptional halts happened, so that a difference between
pyevm.py (no gas) and the filler can be attributed to gas by an observation and not by a guess.

Substitutions made here, all outside the state transition: keccak-256 comes from the fresh C sponge of this unit
(checked against OpenSSL SHA3 in keccak_check.py) because pycryptodome is not installed; the sender is taken from
the filled test instead of being recovered from the signature because no secp256k1 library is installed."""
import sys, os, json, argparse, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..')
sys.path[:0] = [os.path.join(W, 'build/shims'), os.path.join(W, 'dl/execution-specs/src'), os.path.join(W, 'dl/ethereum-types/src'), os.path.join(W, 'dl/ethereum-rlp/src')]
sys.setrecursionlimit(100000)
import types


def _stub(name, fns):
    # The bn128 and KZG precompiles need py_ecc, which is not installed. Their modules are replaced by stand-ins
    # that raise, so a test that reaches them is reported as not runnable. No other part of the specification is replaced.
    m = types.ModuleType(name)
    for f in fns:
        def missing(evm, _f=f): raise NotImplementedError(f'precompile {_f} needs py_ecc, which is not installed')
        setattr(m, f, missing)
    sys.modules[name] = m


_stub('ethereum.forks.cancun.vm.precompiled_contracts.alt_bn128', ['alt_bn128_add', 'alt_bn128_mul', 'alt_bn128_pairing_check'])
_stub('ethereum.forks.cancun.vm.precompiled_contracts.point_evaluation', ['point_evaluation'])
import ethereum
from ethereum_types.bytes import Bytes, Bytes20, Bytes32
from ethereum_types.numeric import U64, U256, Uint
from ethereum_rlp import rlp
from ethereum.forks.cancun import fork, vm
from ethereum.forks.cancun.transactions import LegacyTransaction, decode_transaction
from ethereum.forks.cancun.state_tracker import BlockState, extract_block_diff
from ethereum.state import Account
from ethereum.state_mpt import State, set_account, set_storage, store_code, apply_changes_to_state, state_root
from ethereum import trace as spectrace
from ethereum.exceptions import EthereumException


def hx(x): return bytes.fromhex(x[2:] if x.startswith('0x') else x)
def num(x): return int(x, 16) if str(x).lower().startswith('0x') else int(x)


class Rec:
    def __init__(self): self.ops = set(); self.errors = {}; self.precompiles = set()
    def __call__(self, evm, event, *a, **k):
        n = type(event).__name__
        if n == 'OpStart': self.ops.add(event.op.name)
        elif n == 'OpException': self.errors[type(event.error).__name__] = self.errors.get(type(event.error).__name__, 0) + 1
        elif n == 'PrecompileStart': self.precompiles.add(bytes(event.address).hex())


def run_case(t, p):
    state = State()
    for a, acc in t['pre'].items():
        addr = Bytes20(hx(a)); code = hx(acc['code'])
        set_account(state, addr, Account(nonce=Uint(num(acc['nonce'])), balance=U256(num(acc['balance'])), code_hash=store_code(state, Bytes(code))))
        for k, v in acc.get('storage', {}).items():
            if num(v): set_storage(state, addr, Bytes32(num(k).to_bytes(32, 'big')), U256(num(v)))
    env = t['env']
    bs = BlockState(pre_state=state)
    benv = vm.BlockEnvironment(chain_id=U64(1), state=bs, block_gas_limit=Uint(num(env['currentGasLimit'])), block_hashes=[], coinbase=Bytes20(hx(env['currentCoinbase'])),
                               number=Uint(num(env['currentNumber'])), base_fee_per_gas=Uint(num(env.get('currentBaseFee', '0x0a'))), time=U256(num(env['currentTimestamp'])),
                               prev_randao=Bytes32(num(env.get('currentRandom', '0x0')).to_bytes(32, 'big')), excess_blob_gas=U64(num(env.get('currentExcessBlobGas', '0x0'))),
                               parent_beacon_block_root=Bytes32(b'\0' * 32))
    raw = hx(p['txbytes'])
    tx = rlp.decode_to(LegacyTransaction, raw) if raw[0] >= 0xc0 else decode_transaction(Bytes(raw))
    sender = Bytes20(hx(t['transaction']['sender']))
    fork.recover_sender = lambda *a, **k: sender
    rec = Rec(); spectrace.set_evm_trace(rec)
    out = {'ops': None}
    try:
        fork.process_transaction(benv, vm.BlockOutput(), tx, Uint(0))
        out['txValid'] = True
    except EthereumException as e:
        out['txValid'] = False; out['txError'] = type(e).__name__
    apply_changes_to_state(state, extract_block_diff(bs))
    root = state_root(state)
    out['root'] = '0x' + bytes(root).hex(); out['rootMatches'] = out['root'] == p['hash'].lower()
    st = {}
    for addr, trie in state._storage_tries.items():
        d = {hex(int.from_bytes(k, 'big')): hex(int(v)) for k, v in trie._data.items() if int(v)}
        if d: st[bytes(addr).hex()] = d
    out['storage'] = st; out['ops'] = sorted(rec.ops); out['errors'] = rec.errors; out['precompiles'] = sorted(rec.precompiles)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--exact', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    d, b = a.exact.rsplit('/', 1)
    ld = {'Cancun/stEIP1153_transientStorage': 'Cancun/stEIP1153-transientStorage', 'Cancun/stEIP5656_MCOPY': 'Cancun/stEIP5656-MCOPY', 'Shanghai/stEIP3855_push0': 'Shanghai/stEIP3855-push0'}.get(d, d)
    filled = json.load(open(os.path.join(W, 'dl/legacytests/filled', ld, b + '.json'))); tname = next(iter(filled)); t = filled[tname]
    recs = []
    for p in t['post'].get('Cancun', []):
        ix = p['indexes']; rec = {'dir': d, 'file': b, 'test': tname, 'd': ix['data'], 'g': ix['gas'], 'v': ix['value'], 'fixtureHash': p['hash']}
        if p.get('expectException'): rec['expectException'] = p['expectException']
        try:
            rec.update(run_case(t, p)); rec['status'] = 'ran'
        except NotImplementedError as e:
            rec['status'] = 'unsupported'; rec['why'] = str(e)[:200]
        except RecursionError:
            rec['status'] = 'unsupported'; rec['why'] = 'python recursion limit'
        except Exception as e:
            rec['status'] = 'error'; rec['why'] = f'{type(e).__name__}: {e}'[:300]
        recs.append(rec)
    json.dump({'specVersion': ethereum.__version__, 'records': recs}, open(a.out, 'w'))


if __name__ == '__main__':
    import threading
    threading.stack_size(1024 * 1024 * 1024); th = threading.Thread(target=main); th.start(); th.join()
