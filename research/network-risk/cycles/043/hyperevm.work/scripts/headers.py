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
anchor=int(sys.argv[1]); n=int(sys.argv[2]); eps=dict(x.split('=',1) for x in sys.argv[3:])
out={}
for tag,ep in eps.items():
    hs={}
    nums=list(range(anchor-n+1,anchor+1))
    for i in range(0,len(nums),16):
        body=[{'jsonrpc':'2.0','id':x,'method':'eth_getBlockByNumber','params':[hex(x),False]} for x in nums[i:i+16]]
        r=None
        for k in range(8):
            try:
                r=post(ep,body)
                if isinstance(r,list) and len(r)==len(body) and all(x.get('result') for x in r): break
                r=None
            except Exception as e: r=None
            time.sleep(8)
        if r is None: print('fail',tag,nums[i]); continue
        for x in r: hs[x['id']]=x['result']
        time.sleep(0.5)
    out[tag]=hs
    json.dump(hs,open(f'raw/headers-{tag}-{anchor-n+1}-{anchor}.json','w'))
ref=list(out)[0]
ok_hash=ok_chain=0;agree={t:0 for t in out}
for num in range(anchor-n+1,anchor+1):
    h=out[ref].get(num)
    if not h: continue
    if header_hash(h)==h['hash']: ok_hash+=1
    if num>anchor-n+1 and out[ref].get(num-1) and h['parentHash']==out[ref][num-1]['hash']: ok_chain+=1
    for t in out:
        g=out[t].get(num)
        if g and g['hash']==h['hash'] and g['baseFeePerGas']==h['baseFeePerGas']: agree[t]+=1
print('headers',len(out[ref]),'hash recomputed ok',ok_hash,'parent links ok',ok_chain,'agree',agree)
hs=[out[ref][k] for k in sorted(out[ref])]
import statistics
for lim in sorted(set(int(h['gasLimit'],16) for h in hs)):
    fees=[int(h['baseFeePerGas'],16) for h in hs if int(h['gasLimit'],16)==lim]
    print('gasLimit',lim,'count',len(fees),'min',min(fees),'median',int(statistics.median(fees)),'max',max(fees))
fees=[int(h['baseFeePerGas'],16) for h in hs]
print('all min',min(fees),'median',int(statistics.median(fees)),'max',max(fees),'anchor',int(hs[-1]['baseFeePerGas'],16),'anchor hash',hs[-1]['hash'],'t span',int(hs[-1]['timestamp'],16)-int(hs[0]['timestamp'],16),'ts anchor',int(hs[-1]['timestamp'],16))
