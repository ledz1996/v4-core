"""Recompute a block's receiptsRoot from eth_getBlockReceipts (EIP-2718 typed receipts, MPT keyed by rlp(index)).
Usage: receipts_root.py <rpc> <block number> <tx hash to report>"""
import sys, json, urllib.request, ssl, os
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff'); from evm import keccak
RPC, BN, TX = sys.argv[1], int(sys.argv[2]), sys.argv[3].lower()
def rpc(m, p):
    req = urllib.request.Request(RPC, json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(), {"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=90, context=ssl.create_default_context()) as r: d = json.load(r)
    if 'error' in d: raise SystemExit(d['error'])
    return d['result']
def enc(x):
    if isinstance(x, list):
        b = b''.join(enc(i) for i in x)
        return (bytes([0xc0 + len(b)]) if len(b) < 56 else bytes([0xf7 + len(L := len(b).to_bytes((len(b).bit_length() + 7) // 8, 'big'))]) + L) + b
    if len(x) == 1 and x[0] < 0x80: return x
    return (bytes([0x80 + len(x)]) if len(x) < 56 else bytes([0xb7 + len(L := len(x).to_bytes((len(x).bit_length() + 7) // 8, 'big'))]) + L) + x
I = lambda h: (lambda v: v.to_bytes((v.bit_length() + 7) // 8, 'big'))(int(h, 16))
H = lambda h: bytes.fromhex(h[2:])
def rec(r):
    st = I(r['status']) if 'status' in r else H(r['root'])
    body = enc([st, I(r['cumulativeGasUsed']), H(r['logsBloom']), [[H(l['address']), [H(t) for t in l['topics']], H(l['data'])] for l in r['logs']]])
    t = int(r.get('type', '0x0'), 16)
    return body if t == 0 else bytes([t]) + body
def nib(b): return [n for x in b for n in (x >> 4, x & 15)]
def hp(ns, leaf):
    f = 2 if leaf else 0
    if len(ns) % 2: ns = [f + 1] + ns
    else: ns = [f, 0] + ns
    return bytes(ns[i] * 16 + ns[i + 1] for i in range(0, len(ns), 2))
def ref(node):
    e = enc(node); return e if len(e) < 32 else keccak(e)
def build(items):
    if not items: return b''
    if len(items) == 1:
        k, v = items[0]; return [hp(k, True), v]
    pre = os.path.commonprefix([k for k, _ in items])
    if pre:
        child = build([(k[len(pre):], v) for k, v in items]); return [hp(pre, False), ref_raw(child)]
    br = [b''] * 17
    for i in range(16):
        sub = [(k[1:], v) for k, v in items if k and k[0] == i]
        if sub: br[i] = ref_raw(build(sub))
    for k, v in items:
        if not k: br[16] = v
    return br
def ref_raw(node):
    e = enc(node); return node if len(e) < 32 else keccak(e)
rs = rpc('eth_getBlockReceipts', [hex(BN)]); blk = rpc('eth_getBlockByNumber', [hex(BN), False])
items = [(nib(enc(I(hex(i)) if i else b'')), rec(r)) for i, r in enumerate(rs)]
root = keccak(enc(build(items)))
tx = [r for r in rs if r['transactionHash'].lower() == TX]
print(json.dumps({"rpc": RPC, "block": BN, "hash": blk['hash'], "receiptsRootHeader": blk['receiptsRoot'], "receiptsRootRecomputed": '0x' + root.hex(),
                  "match": '0x' + root.hex() == blk['receiptsRoot'], "nReceipts": len(rs), "txFound": bool(tx), "txLogs": len(tx[0]['logs']) if tx else None}))
