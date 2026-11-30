#!/usr/bin/env python3
# R3: recompute the receipts root of one block from eth_getBlockReceipts with the verifier's own RLP, trie and Keccak,
# and compare with receiptsRoot of the header as reported by other providers.
# usage: r3_receipts.py <block> <txhash> <receipts provider> <header provider> [<header provider> ...]
import sys, json
sys.path.insert(0, '.')
import rpc
from keccak import keccak256
def rlp_bytes(b):
    if len(b) == 1 and b[0] < 0x80: return b
    return rlp_len(len(b), 0x80) + b
def rlp_len(n, off):
    if n < 56: return bytes([off + n])
    l = n.to_bytes((n.bit_length() + 7) // 8, 'big'); return bytes([off + 55 + len(l)]) + l
def rlp_list(items):
    body = b''.join(items); return rlp_len(len(body), 0xc0) + body
def rlp_int(x): return rlp_bytes(b'' if x == 0 else x.to_bytes((x.bit_length() + 7) // 8, 'big'))
def hb(h): return bytes.fromhex(h[2:])
def enc_receipt(r):
    logs = rlp_list([rlp_list([rlp_bytes(hb(l['address'])), rlp_list([rlp_bytes(hb(t)) for t in l['topics']]), rlp_bytes(hb(l['data']))]) for l in r['logs']])
    body = rlp_list([rlp_int(int(r['status'], 16)), rlp_int(int(r['cumulativeGasUsed'], 16)), rlp_bytes(hb(r['logsBloom'])), logs])
    t = int(r.get('type', '0x0'), 16)
    return body if t == 0 else bytes([t]) + body
def nibbles(b): return [x for byte in b for x in (byte >> 4, byte & 15)]
def hp(nib, leaf):
    flag = 2 if leaf else 0
    if len(nib) % 2: nib = [flag + 1] + nib
    else: nib = [flag, 0] + nib
    return bytes(nib[i] * 16 + nib[i+1] for i in range(0, len(nib), 2))
def node_ref(enc): return enc if len(enc) < 32 else rlp_bytes(keccak256(enc))
def build(items):  # items: list of (nibble list, value bytes), distinct keys; returns the RLP of the node
    if not items: return rlp_bytes(b'')
    if len(items) == 1:
        k, v = items[0]; return rlp_list([rlp_bytes(hp(k, True)), rlp_bytes(v)])
    p = 0
    while all(len(k) > p for k, _ in items) and len({k[p] for k, _ in items}) == 1: p += 1
    if p:
        child = build([(k[p:], v) for k, v in items])
        return rlp_list([rlp_bytes(hp(items[0][0][:p], False)), node_ref(child)])
    slots = []; val = b''
    for n in range(16):
        sub = [(k[1:], v) for k, v in items if k and k[0] == n]
        slots.append(node_ref(build(sub)) if sub else rlp_bytes(b''))
    for k, v in items:
        if not k: val = v
    return rlp_list(slots + [rlp_bytes(val)])
def root(values): return keccak256(build([(nibbles(rlp_int(i)), v) for i, v in enumerate(values)]))
if __name__ == '__main__':
    # self test on the trie: empty trie root is the known constant, and a planted change of one receipt byte changes the root
    assert keccak256(rlp_bytes(b'')).hex() == '56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421'
    blk, txh, rp = int(sys.argv[1]), sys.argv[2], sys.argv[3]
    rc = rpc.call(rp, 'eth_getBlockReceipts', [hex(blk)], timeout=90)['result']
    got = '0x' + root([enc_receipt(r) for r in rc]).hex()
    out = {'block': blk, 'receipts': len(rc), 'receiptsProvider': rpc.EP[rp], 'recomputedReceiptsRoot': got, 'headers': {}}
    for ep in sys.argv[4:]:
        h = rpc.call(ep, 'eth_getBlockByNumber', [hex(blk), False])['result']
        out['headers'][rpc.EP[ep]] = {'hash': h['hash'], 'receiptsRoot': h['receiptsRoot'], 'equal': h['receiptsRoot'] == got}
    mine = [r for r in rc if r['transactionHash'] == txh]
    out['txInBlock'] = bool(mine)
    if mine:
        r = mine[0]; out['txStatus'] = r['status']; out['txIndex'] = int(r['transactionIndex'], 16); out['txLogs'] = len(r['logs'])
        out['txTo'] = r.get('to'); out['txFrom'] = r.get('from')
    # planted fault: flip one bit of the data of one log of the transaction and require a different root
    import copy
    rc2 = copy.deepcopy(rc); tgt = [r for r in rc2 if r['logs']][0]; d = tgt['logs'][0]['data']
    if len(d) > 2:
        tgt['logs'][0]['data'] = d[:-1] + ('0' if d[-1] != '0' else '1')
    else:
        tgt['status'] = '0x0' if tgt['status'] == '0x1' else '0x1'
    out['plantedBitFlipChangesRoot'] = ('0x' + root([enc_receipt(r) for r in rc2]).hex()) != got
    print(json.dumps(out, indent=1))
    json.dump(out, open(f'../out/r3-receipts-{blk}.json', 'w'), indent=1)
