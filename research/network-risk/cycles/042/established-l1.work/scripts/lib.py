import json, urllib.request, sha3, time
def rpc(url, method, params, tries=3):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"})
            r = json.loads(urllib.request.urlopen(req, timeout=40).read())
            return r
        except Exception as e:
            last = {"error": {"message": "transport: " + str(e)}}
            time.sleep(1)
    return last
def keccak(b): return sha3.keccak_256(b).digest()
def rlp_decode(b):
    def dec(b, i):
        p = b[i]
        if p < 0x80: return b[i:i+1], i+1
        if p < 0xb8:
            l = p-0x80; return b[i+1:i+1+l], i+1+l
        if p < 0xc0:
            ll = p-0xb7; l = int.from_bytes(b[i+1:i+1+ll], 'big'); return b[i+1+ll:i+1+ll+l], i+1+ll+l
        if p < 0xf8:
            l = p-0xc0; end = i+1+l; j = i+1
        else:
            ll = p-0xf7; l = int.from_bytes(b[i+1:i+1+ll], 'big'); j = i+1+ll; end = j+l
        out = []
        while j < end:
            x, j = dec(b, j); out.append(x)
        return out, end
    x, _ = dec(b, 0); return x
def nibbles(b): return [n for x in b for n in (x >> 4, x & 15)]
def verify_account(state_root, address, proof_nodes):
    """Walk an account proof. Returns (nonce, balance, storageRoot, codeHash) or None if the proof shows absence. Raises on a bad proof."""
    key = nibbles(keccak(bytes.fromhex(address[2:])))
    want = bytes.fromhex(state_root[2:]); i = 0
    for n in proof_nodes:
        raw = bytes.fromhex(n[2:])
        if keccak(raw) != want: raise ValueError("node hash mismatch")
        node = rlp_decode(raw)
        if len(node) == 17:
            nxt = node[key[i]]; i += 1
            if nxt == b'': return None
            want = nxt
        elif len(node) == 2:
            path = nibbles(node[0]); flag = path[0]; path = path[2:] if flag in (0, 2) else path[1:]
            if key[i:i+len(path)] != path: return None
            i += len(path)
            if flag in (2, 3):
                if i != 64: raise ValueError("leaf at wrong depth")
                acc = rlp_decode(node[1])
                return (int.from_bytes(acc[0], 'big'), int.from_bytes(acc[1], 'big'), '0x'+acc[2].hex(), '0x'+acc[3].hex())
            want = node[1]
        else: raise ValueError("bad node")
    raise ValueError("proof ended early")
