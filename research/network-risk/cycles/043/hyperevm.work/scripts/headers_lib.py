#!/usr/bin/env python3
# Fetch N headers ending at an anchor from several endpoints, recompute each hash from the
# RLP of its fields, check the parentHash chain and that the endpoints agree, report base fees.
import json,sys,time,urllib.request,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from keccak import keccak256
assert keccak256(b'').hex()=='c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
def post(ep,body):
    req=urllib.request.Request(ep,data=json.dumps(body).encode(),headers={'content-type':'application/json','user-agent':'curl/8'})
    with urllib.request.urlopen(req,timeout=60) as r: return json.loads(r.read())
def rlp_item(b):
    if len(b)==1 and b[0]<0x80: return b
    if len(b)<56: return bytes([0x80+len(b)])+b
    l=len(b).to_bytes((len(b).bit_length()+7)//8,'big'); return bytes([0xb7+len(l)])+l+b
def rlp_list(items):
    p=b''.join(items)
    if len(p)<56: return bytes([0xc0+len(p)])+p
    l=len(p).to_bytes((len(p).bit_length()+7)//8,'big'); return bytes([0xf7+len(l)])+l+p
def hb(x): return bytes.fromhex(x[2:])
def qb(x):
    n=int(x,16); return n.to_bytes((n.bit_length()+7)//8,'big')
def header_hash(h):
    it=[hb(h['parentHash']),hb(h['sha3Uncles']),hb(h['miner']),hb(h['stateRoot']),hb(h['transactionsRoot']),hb(h['receiptsRoot']),hb(h['logsBloom']),qb(h['difficulty']),qb(h['number']),qb(h['gasLimit']),qb(h['gasUsed']),qb(h['timestamp']),hb(h['extraData']),hb(h['mixHash']),hb(h['nonce'])]
    if 'baseFeePerGas' in h: it.append(qb(h['baseFeePerGas']))
    if 'withdrawalsRoot' in h: it.append(hb(h['withdrawalsRoot']))
    if 'blobGasUsed' in h: it+= [qb(h['blobGasUsed']),qb(h['excessBlobGas'])]
    if 'parentBeaconBlockRoot' in h: it.append(hb(h['parentBeaconBlockRoot']))
    if 'requestsHash' in h: it.append(hb(h['requestsHash']))
    return '0x'+keccak256(rlp_list([rlp_item(x) for x in it])).hex()
