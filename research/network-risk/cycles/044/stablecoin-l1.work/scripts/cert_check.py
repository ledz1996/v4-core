#!/usr/bin/env python3
# Verify an Arc commit certificate: ed25519 signatures of validators over the SSZ precommit for (height, round, block hash).
# usage: cert_check.py CERT.json VALSET_CALL.json GENESIS.json [EXPECTED_BLOCK_HASH]
import sys, json, base64, sha3
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
cert=json.load(open(sys.argv[1]))["result"]; vs=bytes.fromhex(json.load(open(sys.argv[2]))["result"][2:]); gen=open(sys.argv[3]).read().lower()
def u(b,o): return int.from_bytes(b[o:o+32],'big')
# abi: (ContractValidator[]) ; ContractValidator = (uint8 status, bytes publicKey, uint64 votingPower)
arr=u(vs,0); n=u(vs,arr); vals={}
for i in range(n):
    o=arr+32+u(vs,arr+32+32*i)
    status=u(vs,o); pko=o+u(vs,o+32); power=u(vs,o+64); l=u(vs,pko); pk=vs[pko+32:pko+32+l]
    addr="0x"+sha3.keccak_256(pk).digest()[:20].hex()
    vals[addr]={"pk":pk,"power":power,"status":status,"inGenesis":pk.hex() in gen}
total=sum(v["power"] for v in vals.values())
print("active validators",n,"total voting power",total,"public keys of 32 bytes",sum(len(v["pk"])==32 for v in vals.values()),"keys found in genesis.json of the fetched source",sum(v["inGenesis"] for v in vals.values()))
h=cert["height"]; rnd=cert["round"]; bh=bytes.fromhex(cert["block_hash"][2:])
def sign_bytes(addr):
    # SSZ container Vote{typ:u8 tag (Precommit=1), height:u64, round:Option<u32>, value:Option<ValueId>, validator_address:[20]}
    fixed_len=1+8+4+4+20
    rb=b"\x01"+rnd.to_bytes(4,'little'); vb=b"\x01"+bh
    return b"\x01"+h.to_bytes(8,'little')+fixed_len.to_bytes(4,'little')+(fixed_len+len(rb)).to_bytes(4,'little')+bytes.fromhex(addr[2:])+rb+vb
ok=0; power=0; gpower=0; unknown=0; badsig=0; seen=set()
for s in cert["signatures"]:
    a=s["address"].lower(); sig=base64.b64decode(s["signature"])
    if a not in vals: unknown+=1; continue
    if a in seen: continue
    try:
        Ed25519PublicKey.from_public_bytes(vals[a]["pk"]).verify(sig, sign_bytes(a)); ok+=1; power+=vals[a]["power"]; seen.add(a)
        if vals[a]["inGenesis"]: gpower+=vals[a]["power"]
    except Exception as e: badsig+=1
print("certificate height",h,"round",rnd,"block hash",cert["block_hash"])
if len(sys.argv)>4: print("block hash equals expected:",cert["block_hash"].lower()==sys.argv[4].lower())
print("signatures",len(cert["signatures"]),"valid",ok,"invalid",badsig,"from addresses outside the set",unknown)
print("voting power signed",power,"of",total,"more than two thirds:",3*power>2*total)
print("voting power signed by keys that are in genesis.json",gpower,"more than two thirds of the current total:",3*gpower>2*total)
# planted fault: one flipped bit of the block hash must fail every signature
bh=bytes([bh[0]^1])+bh[1:]; f=0
for s in cert["signatures"]:
    a=s["address"].lower()
    if a in vals:
        try: Ed25519PublicKey.from_public_bytes(vals[a]["pk"]).verify(base64.b64decode(s["signature"]), sign_bytes(a)); f+=1
        except Exception: pass
print("planted fault (block hash with one bit flipped): signatures that still verify",f)
