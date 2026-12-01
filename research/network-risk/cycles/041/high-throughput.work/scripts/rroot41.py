"""Receipts root of a block recomputed from eth_getBlockReceipts (hexary Merkle Patricia trie over rlp(index) ->
typed receipt), compared with the header, and the list of Swap logs of the pool in those receipts.
Written for this cycle; shares no code with tools/opdiff or cycle 40. RFAULT=1 changes one data byte of the last log
before hashing; the root must then differ. Usage: rroot41.py <url> <out.json> <block> [block ...]  (or @file)"""
import sys, json, os, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
kp = subprocess.Popen([W + '/build/keccak256'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
def keccak(b):
    kp.stdin.write(b.hex() + '\n'); kp.stdin.flush(); return bytes.fromhex(kp.stdout.readline().strip())
def rl(bs):
    if len(bs) == 1 and bs[0] < 0x80: return bs
    if len(bs) < 56: return bytes([0x80 + len(bs)]) + bs
    n = len(bs).to_bytes((len(bs).bit_length() + 7) // 8, 'big'); return bytes([0xb7 + len(n)]) + n + bs
def rlist(items):
    body = b''.join(items)
    if len(body) < 56: return bytes([0xc0 + len(body)]) + body
    n = len(body).to_bytes((len(body).bit_length() + 7) // 8, 'big'); return bytes([0xf7 + len(n)]) + n + body
def rint(v): return rl(v.to_bytes((v.bit_length() + 7) // 8, 'big'))
def hp(nibs, leaf):
    f = (2 if leaf else 0) + (len(nibs) & 1)
    ns = [f] + ([] if len(nibs) & 1 else [0]) + nibs
    return bytes((ns[i] << 4) | ns[i + 1] for i in range(0, len(ns), 2))
def node_ref(enc): return enc if len(enc) < 32 else rl(keccak(enc))
def build(items):                        # items: list of (nibbles, value), distinct keys
    if not items: return b'\x80'
    if len(items) == 1: return rlist([rl(hp(items[0][0], True)), rl(items[0][1])])
    p = 0
    while all(len(k) > p for k, _ in items) and len({k[p] for k, _ in items}) == 1: p += 1
    if p: return rlist([rl(hp(items[0][0][:p], False)), node_ref(build([(k[p:], v) for k, v in items]))])
    ch = []; val = b''
    for nib in range(16):
        sub = [(k[1:], v) for k, v in items if k and k[0] == nib]
        ch.append(node_ref(build(sub)) if sub else b'\x80')
    for k, v in items:
        if not k: val = v
    return rlist(ch + [rl(val)])
def receipt_bytes(r, fault=False):
    logs = []
    for i, l in enumerate(r['logs']):
        data = bytearray(bytes.fromhex(l['data'][2:]))
        if fault and i == len(r['logs']) - 1 and data: data[-1] ^= 1
        logs.append(rlist([rl(bytes.fromhex(l['address'][2:])), rlist([rl(bytes.fromhex(t[2:])) for t in l['topics']]), rl(bytes(data))]))
    body = rlist([rint(int(r['status'], 16)), rint(int(r['cumulativeGasUsed'], 16)), rl(bytes.fromhex(r['logsBloom'][2:])), rlist(logs)])
    t = int(r.get('type', '0x0'), 16)
    return body if t == 0 else bytes([t]) + body
def receipts_root(rs, fault=False):
    items = []
    for i, r in enumerate(rs):
        k = rint(i); items.append(([x for byte in k for x in (byte >> 4, byte & 15)], receipt_bytes(r, fault and i == len(rs) - 1)))
    return '0x' + keccak(build(items)).hex()
if __name__ == '__main__':
    url, out = sys.argv[1], sys.argv[2]
    blocks = []
    for x in sys.argv[3:]:
        blocks += [int(l) for l in open(x[1:]) if l.strip()] if x.startswith('@') else [int(x)]
    PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'; SWAP = '0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
    POOL = '0xe61e66129b20fb39c91c4628ae4d32a4eda6f4732addeea15eed5d9144510e8e'
    FAULT = os.environ.get('RFAULT') == '1'
    res = []; bad = 0; poolswaps = 0
    for b in blocks:
        h = rpc(url, 'eth_getBlockByNumber', [hex(b), False], 60, 6); rs = rpc(url, 'eth_getBlockReceipts', [hex(b)], 60, 6)
        root = receipts_root(rs, FAULT)
        logs = [l for r in rs for l in r['logs']]
        sw = [l for l in logs if l['address'].lower() == PM and l['topics'][0] == SWAP and len(l['topics']) > 1 and l['topics'][1] == POOL]
        pool_any = sum(1 for l in logs if l['address'].lower() == PM and len(l['topics']) > 1 and l['topics'][1] == POOL)
        ok = root == h['receiptsRoot']; bad += not ok; poolswaps += len(sw)
        res.append({'block': b, 'hash': h['hash'], 'receipts': len(rs), 'logs': len(logs), 'rootOk': ok, 'poolSwapLogs': len(sw), 'poolLogs': pool_any})
    json.dump({'url': url, 'blocks': len(blocks), 'rootMismatch': bad, 'poolSwapLogs': poolswaps, 'fault': FAULT, 'results': res}, open(out, 'w'))
    print(json.dumps({'blocks': len(blocks), 'rootMismatch': bad, 'poolSwapLogs': poolswaps, 'fault': FAULT, 'first': res[:5]}))
