# Independent RLP + MPT verifier (no code shared with tools/opdiff/anchor.py or cycle 40 mpt.py).
# keccak from eth_hash (pysha3 backend).
import json, sys, urllib.request, time
from eth_hash.auto import keccak as K
def call(u, m, p):
    q = urllib.request.Request(u, json.dumps({"jsonrpc":"2.0","id":7,"method":m,"params":p}).encode(),
                               {"content-type":"application/json","user-agent":"curl/8"})
    d = json.load(urllib.request.urlopen(q, timeout=40))
    if "error" in d: raise RuntimeError(str(d["error"]))
    return d["result"]
def B(h): h = h[2:] if h.startswith("0x") else h; h = "0"+h if len(h)%2 else h; return bytes.fromhex(h)
def I(h): return int(h, 16)
# --- RLP encoder
def enc_bytes(b):
    if len(b) == 1 and b[0] < 0x80: return b
    return _len(len(b), 0x80) + b
def enc_list(items):
    body = b"".join(items); return _len(len(body), 0xc0) + body
def _len(n, off):
    if n < 56: return bytes([off+n])
    nb = n.to_bytes((n.bit_length()+7)//8, "big"); return bytes([off+55+len(nb)]) + nb
def enc_int(x): return enc_bytes(b"" if x == 0 else x.to_bytes((x.bit_length()+7)//8, "big"))
# --- RLP decoder (iterative over offsets)
def dec(b, i=0):
    p = b[i]
    if p < 0x80: return b[i:i+1], i+1
    if p <= 0xb7: n = p-0x80; return b[i+1:i+1+n], i+1+n
    if p <= 0xbf: l = p-0xb7; n = int.from_bytes(b[i+1:i+1+l],"big"); s=i+1+l; return b[s:s+n], s+n
    if p <= 0xf7: n = p-0xc0; s = i+1
    else: l = p-0xf7; n = int.from_bytes(b[i+1:i+1+l],"big"); s = i+1+l
    end = s+n; out = []; j = s
    while j < end:
        x, j = dec(b, j); out.append(x)
    assert j == end, "list length"
    return out, end
def walk(root, keyhash, nodes):
    path = []
    for c in keyhash: path += [c >> 4, c & 15]
    expect = root; pos = 0
    for k, raw in enumerate(nodes):
        if K(raw) != expect and not (k > 0 and raw == expect): raise ValueError(f"hash break at node {k}")
        node, e = dec(raw); assert e == len(raw)
        if len(node) == 17:
            if pos == 64: return node[16]
            nxt = node[path[pos]]; pos += 1
            if nxt == b"": return None
            if isinstance(nxt, list): raise ValueError("inline")
            expect = nxt
        else:
            hp = node[0]; nib = []
            for c in hp: nib += [c >> 4, c & 15]
            odd = nib[0] & 1; leaf = nib[0] & 2
            seg = nib[1:] if odd else nib[2:]
            if path[pos:pos+len(seg)] != seg: return None
            pos += len(seg)
            if leaf:
                if pos != 64: raise ValueError("short leaf")
                return node[1]
            expect = node[1]
    raise ValueError("proof ended early")
HDR = ["parentHash","sha3Uncles","miner","stateRoot","transactionsRoot","receiptsRoot","logsBloom","difficulty","number","gasLimit","gasUsed","timestamp","extraData","mixHash","nonce","baseFeePerGas","withdrawalsRoot","blobGasUsed","excessBlobGas","parentBeaconBlockRoot","requestsHash"]
INTS = {"difficulty","number","gasLimit","gasUsed","timestamp","baseFeePerGas","blobGasUsed","excessBlobGas"}
def header_hash(h):
    items = []
    for f in HDR:
        if f not in h or h[f] is None: break
        items.append(enc_int(I(h[f])) if f in INTS else enc_bytes(B(h[f])))
    return "0x" + K(enc_list(items)).hex(), len(items)
if __name__ == "__main__":
    proof_rpc, hdr_rpcs, addr, slots = sys.argv[1], sys.argv[2].split(","), sys.argv[3], [int(s,0) for s in sys.argv[4:]]
    blk = call(proof_rpc, "eth_getBlockByNumber", ["latest", False])
    num = blk["number"]
    pr = call(proof_rpc, "eth_getProof", [addr, ["0x%064x" % s for s in slots], num])
    code = B(call(proof_rpc, "eth_getCode", [addr, num]))
    out = {"proofRpc": proof_rpc, "proofRpcVersion": call(proof_rpc,"web3_clientVersion",[]), "block": I(num), "hashFromProofRpc": blk["hash"], "headers": {}}
    time.sleep(3)
    roots = set()
    for u in hdr_rpcs:
        h = call(u, "eth_getBlockByNumber", [num, False])
        hh, nf = header_hash(h)
        out["headers"][u] = {"clientVersion": call(u,"web3_clientVersion",[]), "hash": h["hash"], "recomputed": hh, "fields": nf, "match": hh == h["hash"], "stateRoot": h["stateRoot"]}
        roots.add(h["stateRoot"])
    fin = {}
    for u in hdr_rpcs:
        try: fin[u] = I(call(u, "eth_getBlockByNumber", ["finalized", False])["number"])
        except Exception as e: fin[u] = str(e)[:80]
    out["finalized"] = fin
    out["oneStateRootAcrossHeaderProviders"] = len(roots) == 1
    root = B(roots.pop())
    acct = walk(root, K(B(addr)), [B(x) for x in pr["accountProof"]])
    a, _ = dec(acct)
    nonce, bal, sroot, chash = [int.from_bytes(x,"big") if j<2 else "0x"+x.hex() for j,x in enumerate(a)]
    out["account"] = {"nonce": nonce, "balance": bal, "storageRoot": sroot, "codeHash": chash,
                      "codeHashEqKeccakGetCode": chash == "0x"+K(code).hex(), "codeLen": len(code)}
    out["slots"] = {}
    for s, sp in zip(slots, pr["storageProof"]):
        v = walk(B(sroot), K(s.to_bytes(32,"big")), [B(x) for x in sp["proof"]])
        val = 0 if v is None else int.from_bytes(dec(v)[0], "big")
        out["slots"][hex(s)] = {"proven": "0x%064x" % val, "rpcSays": sp["value"], "agree": val == I(sp["value"])}
    open(sys.argv[0].replace("mptv.py","")+"../out/code_%d.hex" % out["block"], "w").write(code.hex())
    print(json.dumps(out, indent=1))
