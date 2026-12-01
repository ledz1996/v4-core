#!/usr/bin/env python3
# Fetch a block header and eth_getProof for accounts at the same block, walk the proofs from the state root.
# usage: proof.py URL OUTPREFIX ADDR[:slot,slot] ...
import sys, json, urllib.request, sha3, os
def k(b): return sha3.keccak_256(b).digest()
def rpc(url, m, p):
    req = urllib.request.Request(url, data=json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode(), headers={"content-type":"application/json","user-agent":"curl/8"})
    return json.loads(urllib.request.urlopen(req, timeout=40).read())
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
        if len(nb) >= 32:
            assert k(nb) == want, "node hash mismatch"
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
url, pre = sys.argv[1], sys.argv[2]
bn = rpc(url,"eth_blockNumber",[])["result"]
out = {"url":url,"block":bn,"accounts":{}}
for a in sys.argv[3:]:
    addr, _, sl = a.partition(":"); slots = [s for s in sl.split(",") if s]
    out["accounts"][addr] = {"proof": rpc(url,"eth_getProof",[addr,slots,bn]), "balance": rpc(url,"eth_getBalance",[addr,bn]), "code": rpc(url,"eth_getCode",[addr,bn])}
hdr = rpc(url,"eth_getBlockByNumber",[bn,False])["result"]; out["header"]=hdr
json.dump(out, open(pre+"_"+bn+".json","w"))
root = bytes.fromhex(hdr["stateRoot"][2:])
def enc(x):
    if isinstance(x, list):
        p=b"".join(enc(i) for i in x); return (bytes([0xc0+len(p)]) if len(p)<56 else bytes([0xf7+len(lb(len(p)))])+lb(len(p)))+p
    if len(x)==1 and x[0]<0x80: return x
    return (bytes([0x80+len(x)]) if len(x)<56 else bytes([0xb7+len(lb(len(x)))])+lb(len(x)))+x
def lb(n): return n.to_bytes((n.bit_length()+7)//8,'big')
def hb(h): return bytes.fromhex(h[2:])
def hi(h): return lb(int(h,16))
f=[hb(hdr["parentHash"]),hb(hdr["sha3Uncles"]),hb(hdr["miner"]),hb(hdr["stateRoot"]),hb(hdr["transactionsRoot"]),hb(hdr["receiptsRoot"]),hb(hdr["logsBloom"]),hi(hdr["difficulty"]),hi(hdr["number"]),hi(hdr["gasLimit"]),hi(hdr["gasUsed"]),hi(hdr["timestamp"]),hb(hdr["extraData"]),hb(hdr["mixHash"]),hb(hdr["nonce"])]
for kk,fn in (("baseFeePerGas",hi),("withdrawalsRoot",hb),("blobGasUsed",hi),("excessBlobGas",hi),("parentBeaconBlockRoot",hb),("requestsHash",hb)):
    if kk in hdr and hdr[kk] is not None: f.append(fn(hdr[kk]))
print("block", int(bn,16), "hash", hdr["hash"], "stateRoot", hdr["stateRoot"], "keccak(rlp(header))==hash", "0x"+k(enc(f)).hex()==hdr["hash"])
for c in os.environ.get("CALLS","").split():
    to,data=c.split(":"); r=rpc(url,"eth_call",[{"to":to,"data":data},bn]); out.setdefault("calls",{})[c]=r; print("call",c,r.get("result",r))
json.dump(out, open(pre+"_"+bn+".json","w"))
for addr, d in out["accounts"].items():
    pr = d["proof"]
    if "result" not in pr: print(addr, "proof error", pr); continue
    r = pr["result"]
    leaf = walk(root, bytes.fromhex(addr[2:]), r["accountProof"])
    if leaf is None: print(addr, "proven absent"); continue
    acc,_ = rlp_dec(leaf)
    nonce, bal, sroot, chash = int.from_bytes(acc[0],'big'), int.from_bytes(acc[1],'big'), acc[2], acc[3]
    code = bytes.fromhex(d["code"]["result"][2:])
    print(addr, "proven nonce", nonce, "balance", bal, "codeHash", chash.hex(), "codeLen", len(code), "keccak(code)==codeHash", k(code)==chash, "getBalance", int(d["balance"]["result"],16))
    for sp in r.get("storageProof", []):
        key = bytes.fromhex(sp["key"][2:].rjust(64,'0'))
        v = walk(sroot, key, sp["proof"])
        val = int.from_bytes(rlp_dec(v)[0],'big') if v else 0
        print("   slot", sp["key"], "proven", hex(val), "claimed", sp["value"])
