# Verifier's own RLP and Merkle Patricia proof walker. keccak from the eth-hash package.
import sys, json, hashlib
from eth_hash.auto import keccak

def hx(s):
    s = s[2:] if s.startswith('0x') else s
    if len(s) % 2: s = '0' + s
    return bytes.fromhex(s)

def rlp_dec(b):
    def item(i):
        p = b[i]
        if p < 0x80: return b[i:i+1], i+1
        if p < 0xb8: n = p - 0x80; return b[i+1:i+1+n], i+1+n
        if p < 0xc0:
            ln = p - 0xb7; n = int.from_bytes(b[i+1:i+1+ln], 'big'); s = i+1+ln; return b[s:s+n], s+n
        if p < 0xf8: n = p - 0xc0; s = i+1
        else:
            ln = p - 0xf7; n = int.from_bytes(b[i+1:i+1+ln], 'big'); s = i+1+ln
        out = []; j = s
        while j < s+n:
            v, j = item(j); out.append(v)
        assert j == s+n
        return out, s+n
    v, end = item(0)
    assert end == len(b), 'trailing bytes'
    return v

def rlp_enc(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return _len(len(x), 0x80) + x
    body = b''.join(rlp_enc(e) for e in x)
    return _len(len(body), 0xc0) + body
def _len(n, off):
    if n < 56: return bytes([off + n])
    nb = n.to_bytes((n.bit_length() + 7)//8, 'big')
    return bytes([off + 55 + len(nb)]) + nb

def nibbles(b):
    out = []
    for c in b: out += [c >> 4, c & 15]
    return out

def walk(root, key, proof):
    """Return the value (bytes) at key, or b'' if the proof shows absence. Raises if proof is inconsistent."""
    path = nibbles(keccak(key))
    want = root  # expected hash (32 bytes) or inline node (list)
    pos = 0
    nodes = [hx(p) for p in proof]
    idx = 0
    while True:
        if isinstance(want, list):
            node = want
        else:
            if want == b'':
                return b''
            assert idx < len(nodes), 'proof too short'
            raw = nodes[idx]; idx += 1
            assert keccak(raw) == want, 'hash mismatch at node %d' % (idx-1)
            node = rlp_dec(raw)
        if len(node) == 17:
            if pos == len(path):
                return node[16]
            nxt = node[path[pos]]; pos += 1
            want = nxt if isinstance(nxt, list) or len(nxt) in (0, 32) else None
            assert want is not None, 'bad child ref'
        elif len(node) == 2:
            enc = nibbles(node[0]); flag = enc[0]
            seg = enc[2:] if flag in (0, 2) else enc[1:]
            leaf = flag in (2, 3)
            if path[pos:pos+len(seg)] != seg:
                return b''
            pos += len(seg)
            if leaf:
                assert pos == len(path), 'leaf before end of path'
                return node[1]
            want = node[1]
        else:
            raise AssertionError('bad node length %d' % len(node))

HEADER_FIELDS = ['parentHash', 'sha3Uncles', 'miner', 'stateRoot', 'transactionsRoot', 'receiptsRoot', 'logsBloom',
                 'difficulty', 'number', 'gasLimit', 'gasUsed', 'timestamp', 'extraData', 'mixHash', 'nonce',
                 'baseFeePerGas', 'withdrawalsRoot', 'blobGasUsed', 'excessBlobGas', 'parentBeaconBlockRoot', 'requestsHash']
INTS = {'difficulty', 'number', 'gasLimit', 'gasUsed', 'timestamp', 'baseFeePerGas', 'blobGasUsed', 'excessBlobGas'}
def header_hash(h):
    items = []
    for f in HEADER_FIELDS:
        if f not in h or h[f] is None: break
        if f in INTS:
            v = int(h[f], 16); items.append(v.to_bytes((v.bit_length()+7)//8, 'big'))
        else:
            items.append(hx(h[f]))
    return keccak(rlp_enc(items)), len(items)
