"""Recompute, for every PoolManager block served by the official endpoint: the header hash from the RLP of the header
fields, the receipts root from the receipts (bloom rebuilt from the logs), and the header's logs bloom. Insert-based trie.
A fault can be planted with PLANT=<block>:<what> (data bit flip in a log, status flip, gas change) to measure detection."""
import sys, os, json, gzip
sys.path.insert(0, 'scripts')
from keccak import keccak256
def rlp(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return _len(len(x), 0x80) + x
    b = b''.join(rlp(i) for i in x)
    return _len(len(b), 0xc0) + b
def _len(n, off):
    if n < 56: return bytes([off + n])
    s = n.to_bytes((n.bit_length() + 7) // 8, 'big')
    return bytes([off + 55 + len(s)]) + s
def num(h):
    v = int(h, 16)
    return v.to_bytes((v.bit_length() + 7) // 8, 'big')
def hb(h): return bytes.fromhex(h[2:])
# ---- insert-based hexary trie ----
def nib(k): return [n for b in k for n in (b >> 4, b & 15)]
def hp(nibs, leaf):
    f = 2 if leaf else 0
    if len(nibs) % 2: nibs = [f + 1] + nibs
    else: nibs = [f, 0] + nibs
    return bytes(nibs[i] * 16 + nibs[i + 1] for i in range(0, len(nibs), 2))
class Node:
    pass
def insert(node, key, val):
    if node is None: return ('leaf', key, val)
    if node[0] == 'leaf' or node[0] == 'ext':
        k = node[1]; c = 0
        while c < len(k) and c < len(key) and k[c] == key[c]: c += 1
        if node[0] == 'leaf' and c == len(k) and c == len(key): return ('leaf', key, val)
        if node[0] == 'ext' and c == len(k): return ('ext', k, insert(node[2], key[c:], val))
        br = [None] * 17
        if node[0] == 'leaf':
            if c == len(k): br[16] = node[2]
            else: br[k[c]] = ('leaf', k[c + 1:], node[2])
        else:
            rest = k[c + 1:]
            br[k[c]] = node[2] if not rest else ('ext', rest, node[2])
        if c == len(key): br[16] = val
        else: br[key[c]] = ('leaf', key[c + 1:], val)
        b = ('branch', br)
        return b if c == 0 else ('ext', key[:c], b)
    br = list(node[1])
    if not key: br[16] = val
    else: br[key[0]] = insert(br[key[0]], key[1:], val)
    return ('branch', br)
def enc(node):
    if node is None: return b''
    if node[0] == 'leaf': r = rlp([hp(list(node[1]), True), node[2]])
    elif node[0] == 'ext': r = rlp([hp(list(node[1]), False), RawOrHash(node[2])])
    else: r = rlp([RawOrHash(c) if i < 16 else (c or b'') for i, c in enumerate(node[1])])
    return r
class Raw(bytes): pass
def RawOrHash(node):
    if node is None: return b''
    e = enc(node)
    if len(e) < 32: return Raw(e)
    return keccak256(e)
_rlp0 = rlp
def rlp(x):
    if isinstance(x, Raw): return bytes(x)
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return _len(len(x), 0x80) + x
    b = b''.join(rlp(i) for i in x)
    return _len(len(b), 0xc0) + b
def trie_root(items):
    root = None
    for k, v in items: root = insert(root, nib(k), v)
    if root is None: return keccak256(rlp(b''))
    return keccak256(enc(root))
def bloom_of(logs):
    b = 0
    for l in logs:
        for item in [hb(l['address'])] + [hb(t) for t in l['topics']]:
            h = keccak256(item)
            for i in (0, 2, 4):
                bit = ((h[i] << 8) | h[i + 1]) & 2047
                b |= 1 << bit
    return b.to_bytes(256, 'big')
def receipt_bytes(r):
    logs = [[hb(l['address']), [hb(t) for t in l['topics']], hb(l['data'])] for l in r['logs']]
    body = rlp([num(r['status']), num(r['cumulativeGasUsed']), bloom_of(r['logs']), logs])
    t = int(r['type'], 16)
    return body if t == 0 else bytes([t]) + body
def receipts_root(receipts):
    rs = [r for r in receipts if int(r['cumulativeGasUsed'], 16) != 0]
    return trie_root([(rlp(num(hex(i))), receipt_bytes(r)) for i, r in enumerate(rs)]), rs
def header_hash(b):
    f = [hb(b['parentHash']), hb(b['sha3Uncles']), hb(b['miner']), hb(b['stateRoot']), hb(b['transactionsRoot']), hb(b['receiptsRoot']),
         hb(b['logsBloom']), num(b['difficulty']), num(b['number']), num(b['gasLimit']), num(b['gasUsed']), num(b['timestamp']),
         hb(b['extraData']), hb(b['mixHash']), hb(b['nonce'])]
    if 'baseFeePerGas' in b: f.append(num(b['baseFeePerGas']))
    if 'withdrawalsRoot' in b: f.append(hb(b['withdrawalsRoot']))
    if 'blobGasUsed' in b: f.append(num(b['blobGasUsed'])); f.append(num(b['excessBlobGas']))
    if 'parentBeaconBlockRoot' in b: f.append(hb(b['parentBeaconBlockRoot']))
    if 'requestsHash' in b: f.append(hb(b['requestsHash']))
    return keccak256(rlp(f))
if __name__ == '__main__':
    ep = sys.argv[1]
    plant = os.environ.get('PLANT')
    res = {'blocks': 0, 'hashOk': 0, 'rootOk': 0, 'bloomOk': 0, 'gasOk': 0, 'bad': [], 'stateRootZero': 0, 'receipts': 0}
    out = {}
    for fn in sorted(os.listdir(f'raw/blocks-{ep}'), key=lambda s: int(s.split('.')[0])):
        d = json.load(gzip.open(f'raw/blocks-{ep}/{fn}', 'rt'))
        b, rc = d['block'], d['receipts']
        n = int(b['number'], 16)
        if plant and int(plant.split(':')[0]) == n:
            what = plant.split(':')[1]
            tgt = [r for r in rc if int(r['cumulativeGasUsed'], 16) != 0 and r['logs']][0]
            if what == 'data': l = tgt['logs'][0]; l['data'] = l['data'][:-1] + ('0' if l['data'][-1] != '0' else '1') if len(l['data']) > 2 else '0x01'
            elif what == 'status': tgt['status'] = '0x0' if tgt['status'] == '0x1' else '0x1'
            elif what == 'gas': tgt['cumulativeGasUsed'] = hex(int(tgt['cumulativeGasUsed'], 16) + 1)
            elif what == 'topic': l = tgt['logs'][0]; l['topics'][0] = l['topics'][0][:-1] + ('0' if l['topics'][0][-1] != '0' else '1')
            elif what == 'drop': tgt['logs'].pop()
        res['blocks'] += 1
        hh = header_hash(b).hex(); ok_h = '0x' + hh == b['hash']
        root, rs = receipts_root(rc); ok_r = '0x' + root.hex() == b['receiptsRoot']
        bl = 0
        for r in rs: bl |= int.from_bytes(bloom_of(r['logs']), 'big')
        ok_b = bl == int(b['logsBloom'], 16)
        ok_g = (int(rs[-1]['cumulativeGasUsed'], 16) if rs else 0) == int(b['gasUsed'], 16)
        res['hashOk'] += ok_h; res['rootOk'] += ok_r; res['bloomOk'] += ok_b; res['gasOk'] += ok_g; res['receipts'] += len(rs)
        res['stateRootZero'] += int(b['stateRoot'], 16) == 0
        if not (ok_h and ok_r and ok_b and ok_g): res['bad'].append({'block': n, 'hash': ok_h, 'root': ok_r, 'bloom': ok_b, 'gas': ok_g})
        out[n] = {'hash': b['hash'], 'receiptsRoot': b['receiptsRoot'], 'pyRoot': '0x' + root.hex(), 'stateRoot': b['stateRoot']}
    res['bad'] = res['bad'][:20]
    print(json.dumps(res))
    if not plant: json.dump(out, open(f'out/roots-{ep}.json', 'w'))
