import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpt import *
fault = sys.argv[1] if len(sys.argv) > 1 else None
lc = json.load(open('out/lc_fu2.json'))
assert lc['signature_valid'] and lc['finality_branch_ok'] and lc['finalized_exec_branch_ok']
sroot = hx(lc['finalized_exec']['state_root'])
p = json.load(open('raw/proof2935_flashbots.json'))['result']
acct = rlp_dec(walk(sroot, hx(p['address']), p['accountProof']))
out = {'signed_block': lc['finalized_exec'], 'history_account': {'nonce': int.from_bytes(acct[0], 'big'), 'codeHash': '0x'+acct[3].hex()}, 'fault': fault}
expect = {26527059: '0x9673c97d5f76e94ba107d2b892a34e21f03ace62ae8b6b5a860027d35aad1864',
          26527155: '0x5573d4fb9804e52e8d56e9ab2ab26c62644cd3ab132dc3f22e32849c1df27404'}
for num, h in expect.items():
    k = num % 8191
    sp = [s for s in p['storageProof'] if int(s['key'], 16) == k][0]
    pr = list(sp['proof'])
    if fault == 'mid_node_nibble':
        b = bytearray(hx(pr[1])); b[5] ^= 0x10; pr[1] = '0x'+b.hex()
    v = walk(acct[2], k.to_bytes(32, 'big'), pr)
    val = '0x%064x' % int.from_bytes(rlp_dec(v), 'big')
    out[str(num)] = {'slot': k, 'proven': val, 'cycle40_hash': h, 'equal': val == h}
print(json.dumps(out, indent=1))
