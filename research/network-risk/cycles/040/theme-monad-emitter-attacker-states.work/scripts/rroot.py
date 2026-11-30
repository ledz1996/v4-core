"""Recompute the receipts root of a Monad block from eth_getBlockReceipts (one endpoint) and compare it with the receiptsRoot
of the header served by two other endpoints. RLP and the hexary Merkle Patricia trie are written here; keccak is evm.keccak.
The trie code is checked on the empty root; its real check is that it reproduces the header's root, which a wrong trie cannot do by accident.
usage: python3 -I rroot.py <txhash> [...]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
from evm import keccak
from rpc40 import R, EP, PM, W
def rlp(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return _len(len(x), 0x80) + x
    b = b''.join(rlp(i) for i in x); return _len(len(b), 0xc0) + b
def _len(n, off):
    if n < 56: return bytes([off + n])
    bl = n.to_bytes((n.bit_length() + 7) // 8, 'big'); return bytes([off + 55 + len(bl)]) + bl
def ib(n): return b'' if n == 0 else n.to_bytes((n.bit_length() + 7) // 8, 'big')
def hp(nib, leaf):
    f = (2 if leaf else 0) + (len(nib) & 1)
    nib = ([f] if len(nib) & 1 else [f, 0]) + list(nib)
    return bytes(nib[i] << 4 | nib[i + 1] for i in range(0, len(nib), 2))
def node(items):
    """items: sorted list of (nibble tuple, value). Returns the node's RLP structure (list) or b''."""
    if not items: return b''
    if len(items) == 1: return [hp(items[0][0], True), items[0][1]]
    pre = 0
    while all(len(k) > pre for k, _ in items) and len({k[pre] for k, _ in items}) == 1: pre += 1
    if pre: return [hp(items[0][0][:pre], False), ref(node([(k[pre:], v) for k, v in items]))]
    br = []
    for i in range(16): br.append(ref(node([(k[1:], v) for k, v in items if k and k[0] == i])))
    val = [v for k, v in items if not k]
    return br + [val[0] if val else b'']
def ref(n):
    if n == b'': return b''
    e = rlp(n); return n if len(e) < 32 else keccak(e)
def root(pairs):
    items = sorted((tuple(x for b in k for x in (b >> 4, b & 15)), v) for k, v in pairs)
    n = node(items); return keccak(rlp(n))
assert root([]).hex() == '56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421'
def receipt_rlp(rc):
    logs = [[bytes.fromhex(l['address'][2:]), [bytes.fromhex(t[2:]) for t in l['topics']], bytes.fromhex(l['data'][2:])] for l in rc['logs']]
    body = rlp([ib(int(rc['status'], 16)), ib(int(rc['cumulativeGasUsed'], 16)), bytes.fromhex(rc['logsBloom'][2:]), logs])
    t = int(rc.get('type', '0x0'), 16)
    return body if t == 0 else bytes([t]) + body
out = []
for h in sys.argv[1:]:
    rc0 = R(EP['official'], 'eth_getTransactionReceipt', [h]); bn = rc0['blockNumber']
    rcs = R(EP['official'], 'eth_getBlockReceipts', [bn])
    r = root([(rlp(ib(i)), receipt_rlp(rc)) for i, rc in enumerate(rcs)])
    hd = {}
    for n in ('monadinfra', 'drpc', 'rpc1'):
        try:
            x = R(EP[n], 'eth_getBlockByNumber', [bn, False], tries=2)
            if x: hd[n] = x
        except Exception: pass
    assert len(hd) >= 2
    mine = [rc for rc in rcs if rc['transactionHash'] == h][0]
    rec = {'tx': h, 'block': int(bn, 16), 'receipts': len(rcs), 'recomputedReceiptsRoot': '0x' + r.hex(),
           'headers': {n: {'hash': x['hash'], 'receiptsRoot': x['receiptsRoot']} for n, x in hd.items()},
           'rootEqual': all(x['receiptsRoot'] == '0x' + r.hex() for x in hd.values()), 'oneHash': len({x['hash'] for x in hd.values()}) == 1,
           'status': mine['status'], 'pmLogsInReceipt': sum(1 for l in mine['logs'] if l['address'].lower() == PM)}
    out.append(rec); print(rec)
json.dump(out, open(os.path.join(W, 'out', 'receipts-root.json'), 'w'), indent=1)
