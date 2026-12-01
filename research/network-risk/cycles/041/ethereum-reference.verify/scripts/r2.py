import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpt import *
fault = sys.argv[1] if len(sys.argv) > 1 else None
lc = json.load(open('out/lc_chainsafe.json'))['finalized_exec']
sroot = hx(lc['state_root'])
out = {'signed_block': lc, 'fault': fault}
for f in ['raw/hdr_1rpc.io_eth.json', 'raw/hdr_rpc.flashbots.net.json']:
    h = json.load(open(f))['result']
    hh, n = header_hash(h)
    out[f] = {'recomputed_hash': '0x'+hh.hex(), 'fields': n, 'served_hash': h['hash'], 'stateRoot': h['stateRoot'],
              'matches_signed_block_hash': '0x'+hh.hex() == lc['block_hash'], 'stateRoot_matches_signed': h['stateRoot'] == lc['state_root']}
p = json.load(open('raw/proof_flashbots.json'))['result']
proof = list(p['accountProof'])
if fault == 'account_node_byte':
    b = bytearray(hx(proof[-1])); b[-1] ^= 1; proof[-1] = '0x'+b.hex()
acct_rlp = walk(sroot, hx(p['address']), proof)
nonce, bal, storage_root, code_hash = rlp_dec(acct_rlp)
out['account'] = {'nonce': int.from_bytes(nonce, 'big'), 'balance_wei': int.from_bytes(bal, 'big'),
                  'storageRoot': '0x'+storage_root.hex(), 'codeHash': '0x'+code_hash.hex()}
code = hx(json.load(open('raw/code_rpc.flashbots.net.json'))['result'])
out['code'] = {'len': len(code), 'keccak': '0x'+keccak(code).hex(), 'matches_proven_codeHash': keccak(code) == code_hash,
               'sha256_prefix': __import__('hashlib').sha256(code).hexdigest()[:16]}
slots = {}
for sp in p['storageProof']:
    k = int(sp['key'], 16).to_bytes(32, 'big')
    pr = list(sp['proof'])
    if fault == 'storage_swap_value' and int(sp['key'], 16) == 0:
        pr = list(p['storageProof'][2]['proof'])
    v = walk(storage_root, k, pr)
    val = int.from_bytes(rlp_dec(v), 'big') if v else 0
    slots[hex(int(sp['key'], 16))] = {'proven': hex(val), 'rpc_value': sp['value'], 'agree': val == int(sp['value'], 16)}
out['slots'] = slots
print(json.dumps(out, indent=1))
