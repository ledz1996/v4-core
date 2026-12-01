# Minimal RLP and Merkle Patricia helpers shared by the scripts of this unit.
import sha3, json, urllib.request
def k(b): return sha3.keccak_256(b).digest()
def lb(n): return n.to_bytes((n.bit_length()+7)//8,'big')
def enc(x):
    if isinstance(x, list):
        p=b"".join(enc(i) for i in x); return (bytes([0xc0+len(p)]) if len(p)<56 else bytes([0xf7+len(lb(len(p)))])+lb(len(p)))+p
    if len(x)==1 and x[0]<0x80: return x
    return (bytes([0x80+len(x)]) if len(x)<56 else bytes([0xb7+len(lb(len(x)))])+lb(len(x)))+x
def rlp_dec(b, i=0):
    x = b[i]
    if x < 0x80: return b[i:i+1], i+1
    if x < 0xb8: l=x-0x80; return b[i+1:i+1+l], i+1+l
    if x < 0xc0: ll=x-0xb7; l=int.from_bytes(b[i+1:i+1+ll],'big'); return b[i+1+ll:i+1+ll+l], i+1+ll+l
    if x < 0xf8: l=x-0xc0; s=i+1
    else: ll=x-0xf7; l=int.from_bytes(b[i+1:i+1+ll],'big'); s=i+1+ll
    out=[]; j=s
    while j < s+l:
        v,j = rlp_dec(b,j); out.append(v)
    return out, s+l
def nibbles(b): return [n for x in b for n in (x>>4, x&15)]
def walk(root, key, proof):
    path = nibbles(k(key)); want = root; pi = 0
    for raw in proof:
        nb = bytes.fromhex(raw[2:])
        if len(nb) >= 32: assert k(nb) == want, "node hash mismatch"
        node,_ = rlp_dec(nb)
        if len(node) == 17:
            if pi == len(path): return node[16]
            want = node[path[pi]]; pi += 1
            if want == b'': return None
        else:
            hp = nibbles(node[0]); flag = hp[0]; seg = hp[1:] if flag & 1 else hp[2:]
            if path[pi:pi+len(seg)] != seg: return None
            pi += len(seg)
            if flag & 2: return node[1]
            want = node[1]
    raise Exception("proof ended early")
def hp(nibs, leaf):
    f = 2 if leaf else 0
    nibs = [f+1]+nibs if len(nibs)%2 else [f,0]+nibs
    return bytes(nibs[i]*16+nibs[i+1] for i in range(0,len(nibs),2))
def _node(items):  # items: list of (nibble list, value bytes), distinct keys
    if not items: return b''
    if len(items)==1: return [hp(items[0][0],True), items[0][1]]
    pre=0
    while all(len(it[0])>pre for it in items) and len({it[0][pre] for it in items})==1: pre+=1
    if pre:
        return [hp(items[0][0][:pre],False), _ref(_node([(n[pre:],v) for n,v in items]))]
    br=[b'']*17
    for d in range(16):
        sub=[(n[1:],v) for n,v in items if n and n[0]==d]
        if sub: br[d]=_ref(_node(sub))
    for n,v in items:
        if not n: br[16]=v
    return br
def _ref(node):
    e=enc(node); return node if len(e)<32 else k(e)
def trie_root(pairs):
    n=_node([(nibbles(kk),v) for kk,v in pairs]); return k(enc(n)) if n!=b'' else k(b'\x80')
def hb(h): return bytes.fromhex(h[2:])
def hi(h): return lb(int(h,16))
def header_hash(hdr, extra=()):
    f=[hb(hdr["parentHash"]),hb(hdr["sha3Uncles"]),hb(hdr["miner"]),hb(hdr["stateRoot"]),hb(hdr["transactionsRoot"]),hb(hdr["receiptsRoot"]),hb(hdr["logsBloom"]),hi(hdr["difficulty"]),hi(hdr["number"]),hi(hdr["gasLimit"]),hi(hdr["gasUsed"]),hi(hdr["timestamp"]),hb(hdr["extraData"]),hb(hdr["mixHash"]),hb(hdr["nonce"])]
    for kk,fn in (("baseFeePerGas",hi),("withdrawalsRoot",hb),("blobGasUsed",hi),("excessBlobGas",hi),("parentBeaconBlockRoot",hb),("requestsHash",hb)):
        if kk in hdr and hdr[kk] is not None: f.append(fn(hdr[kk]))
    return "0x"+k(enc(f)).hex()
def receipt_bytes(r):
    logs=[[hb(l["address"]),[hb(t) for t in l["topics"]],hb(l["data"])] for l in r["logs"]]
    st = hi(r["status"]) if "status" in r and r["status"] is not None else hb(r["root"])
    body=enc([st,hi(r["cumulativeGasUsed"]),hb(r["logsBloom"]),logs])
    t=int(r.get("type","0x0"),16)
    return body if t==0 else bytes([t])+body
def receipts_root(rs): return "0x"+trie_root([(enc(lb(i)),receipt_bytes(r)) for i,r in enumerate(rs)]).hex()
def mkrpc(url):
    def rpc(m,p):
        req = urllib.request.Request(url, data=json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode(), headers={"content-type":"application/json","user-agent":"curl/8"})
        return json.loads(urllib.request.urlopen(req, timeout=60).read())
    return rpc
