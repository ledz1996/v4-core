#!/usr/bin/env python3
"""Verify an eth_getProof account proof against the stateRoot of a block header file.
usage: verify_account_proof.py PROOF_JSON BLOCK_JSON"""
import json, sys, sha3
def k(b): return sha3.keccak_256(b).digest()
def rlp_decode(b, i=0):
    p = b[i]
    if p < 0x80: return b[i:i+1], i+1
    if p < 0xb8:
        n = p-0x80; return b[i+1:i+1+n], i+1+n
    if p < 0xc0:
        ll = p-0xb7; n = int.from_bytes(b[i+1:i+1+ll], 'big'); return b[i+1+ll:i+1+ll+n], i+1+ll+n
    if p < 0xf8: n = p-0xc0; s = i+1
    else:
        ll = p-0xf7; n = int.from_bytes(b[i+1:i+1+ll], 'big'); s = i+1+ll
    out = []; j = s
    while j < s+n:
        x, j = rlp_decode(b, j); out.append(x)
    return out, s+n
def nibbles(b): return [x for byte in b for x in (byte >> 4, byte & 15)]
proof = json.load(open(sys.argv[1]))["result"]; block = json.load(open(sys.argv[2]))["result"]
root = bytes.fromhex(block["stateRoot"][2:])
addr = bytes.fromhex(proof["address"][2:]); path = nibbles(k(addr)); want = root; pos = 0; leaf = None
for nh in proof["accountProof"]:
    node = bytes.fromhex(nh[2:]); assert k(node) == want, "node hash mismatch"
    items, _ = rlp_decode(node)
    if len(items) == 17:
        want = items[path[pos]]; pos += 1
    else:
        hp = nibbles(items[0]); flag = hp[0]; key = hp[1:] if flag & 1 else hp[2:]
        assert path[pos:pos+len(key)] == key, "path mismatch"; pos += len(key)
        if flag & 2: leaf = items[1]
        else: want = items[1]
assert leaf is not None and pos == 64
acct, _ = rlp_decode(leaf)
bal = int.from_bytes(acct[1], 'big')
assert bal == int(proof["balance"], 16)
print(json.dumps({"block": int(block["number"], 16), "blockHash": block["hash"], "stateRoot": block["stateRoot"], "address": proof["address"], "provenBalanceWei": str(bal), "provenNonce": int.from_bytes(acct[0], 'big'), "codeHash": "0x"+acct[3].hex(), "verified": True}))
