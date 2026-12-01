# Verify a light client bootstrap and finality update with the verifier's own SSZ and BLS code.
# usage: python3 -I lc.py <bootstrap.json> <finality_update.json> [fault]
import sys, json, hashlib, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mybls

def H(a, b): return hashlib.sha256(a + b).digest()
def hx(s): return bytes.fromhex(s[2:] if s.startswith('0x') else s)
def merkleize(chunks, limit=None):
    n = len(chunks) if limit is None else limit
    size = 1
    while size < max(n, 1): size *= 2
    layer = list(chunks) + [b'\x00'*32]*(size - len(chunks))
    while len(layer) > 1:
        layer = [H(layer[i], layer[i+1]) for i in range(0, len(layer), 2)]
    return layer[0]
def u64(v): return int(v).to_bytes(8, 'little') + b'\x00'*24
def u256(v): return int(v).to_bytes(32, 'little')
def b32(v): return hx(v)
def bytes_chunks(b):
    b = b + b'\x00'*((-len(b)) % 32)
    return [b[i:i+32] for i in range(0, len(b), 32)] or [b'\x00'*32]
def pubkey_root(pk): return merkleize(bytes_chunks(hx(pk)))
def header_root(h):
    return merkleize([u64(h['slot']), u64(h['proposer_index']), b32(h['parent_root']), b32(h['state_root']), b32(h['body_root'])])
def exec_header_root(e):
    extra = hx(e['extra_data'])
    extra_root = H(merkleize(bytes_chunks(extra) if extra else [], 1), len(extra).to_bytes(32, 'little'))
    fields = [b32(e['parent_hash']), hx(e['fee_recipient']) + b'\x00'*12, b32(e['state_root']), b32(e['receipts_root']),
              merkleize(bytes_chunks(hx(e['logs_bloom']))), b32(e['prev_randao']), u64(e['block_number']), u64(e['gas_limit']),
              u64(e['gas_used']), u64(e['timestamp']), extra_root, u256(e['base_fee_per_gas']), b32(e['block_hash']),
              b32(e['transactions_root']), b32(e['withdrawals_root']), u64(e['blob_gas_used']), u64(e['excess_blob_gas'])]
    return merkleize(fields)
def branch_ok(leaf, branch, depth, index, root):
    assert len(branch) == depth
    v = leaf
    for i in range(depth):
        v = H(hx(branch[i]), v) if (index >> i) & 1 else H(v, hx(branch[i]))
    return v == root
def committee_root(c):
    return H(merkleize([pubkey_root(p) for p in c['pubkeys']]), pubkey_root(c['aggregate_pubkey']))
GVR = hx('0x4b363db94e286120d76eb905340fdd4e54bfe9f06bf33ff6cf5ad27f511bfe95')
FORKS = [(411392, '06000000'), (364032, '05000000'), (269568, '04000000'), (194048, '03000000'), (144896, '02000000'), (74240, '01000000'), (0, '00000000')]
def fork_version(epoch):
    for e, v in FORKS:
        if epoch >= e: return bytes.fromhex(v)
def lc_header_ok(lh):
    b = lh['beacon']
    return branch_ok(exec_header_root(lh['execution']), lh['execution_branch'], 4, 9, hx(b['body_root']))

def main(bpath, upath, fault=None):
    out = {}
    bs = json.load(open(bpath)); bs = bs.get('data', bs)
    up = json.load(open(upath)); up = up.get('data', up)
    bh = bs['header']['beacon']
    out['bootstrap_header_root'] = '0x' + header_root(bh).hex()
    out['bootstrap_slot'] = int(bh['slot'])
    out['bootstrap_exec_branch_ok'] = lc_header_ok(bs['header'])
    croot = committee_root(bs['current_sync_committee'])
    out['committee_root'] = '0x' + croot.hex()
    out['committee_branch_ok'] = branch_ok(croot, bs['current_sync_committee_branch'], 6, 86 - 64, hx(bh['state_root']))
    # aggregate_pubkey consistency: sum of 512 keys
    agg = None
    for p in bs['current_sync_committee']['pubkeys']: agg = mybls.g1add(agg, mybls.g1_decompress(hx(p)))
    out['aggregate_pubkey_is_sum'] = agg == mybls.g1_decompress(hx(bs['current_sync_committee']['aggregate_pubkey']))
    att = up['attested_header']['beacon']; fin = up['finalized_header']['beacon']
    out['attested_slot'] = int(att['slot']); out['finalized_slot'] = int(fin['slot'])
    out['signature_slot'] = int(up['signature_slot'])
    out['finalized_header_root'] = '0x' + header_root(fin).hex()
    out['finality_branch_ok'] = branch_ok(header_root(fin), up['finality_branch'], 7, 169 - 128, hx(att['state_root']))
    out['attested_exec_branch_ok'] = lc_header_ok(up['attested_header'])
    out['finalized_exec_branch_ok'] = lc_header_ok(up['finalized_header'])
    ex = up['finalized_header']['execution']
    out['finalized_exec'] = {'block_number': int(ex['block_number']), 'block_hash': ex['block_hash'], 'state_root': ex['state_root']}
    sp = out['signature_slot'] // 8192; bp = out['bootstrap_slot'] // 8192
    out['periods'] = [bp, sp]
    assert sp == bp, 'signature period differs from bootstrap period'
    bits = hx(up['sync_aggregate']['sync_committee_bits'])
    bitlist = [(bits[i // 8] >> (i % 8)) & 1 for i in range(512)]
    out['participants'] = sum(bitlist)
    pks = [hx(p) for p, bit in zip(bs['current_sync_committee']['pubkeys'], bitlist) if bit]
    fv = fork_version(max(out['signature_slot'], 1) - 1 >> 5)
    fdr = H(fv + b'\x00'*28, GVR)
    domain = bytes.fromhex('07000000') + fdr[:28]
    signing_root = H(header_root(att), domain)
    sig = hx(up['sync_aggregate']['sync_committee_signature'])
    if fault == 'signing_root_bit': signing_root = bytes([signing_root[0] ^ 1]) + signing_root[1:]
    if fault == 'drop_participant': pks = pks[1:]
    if fault == 'fork_version': domain = bytes.fromhex('07000000') + H(bytes.fromhex('05000000') + b'\x00'*28, GVR)[:28]; signing_root = H(header_root(att), domain)
    out['fork_version'] = '0x' + fv.hex()
    out['signing_root'] = '0x' + signing_root.hex()
    out['signature_valid'] = mybls.fast_aggregate_verify(pks, signing_root, sig)
    out['fault'] = fault
    return out

if __name__ == '__main__':
    print(json.dumps(main(*sys.argv[1:]), indent=1))
