import sys,json,time
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load()
RET='5f526020 5ff3'.replace(' ','')
PROG={
 'PUSH0':'5f'+RET,
 'TSTORE_TLOAD':'602a60015d60015c'+RET,
 'MCOPY':'602a5f5260205f60205e60206020f3',
 'COINBASE':'41'+RET,'NUMBER':'43'+RET,'TIMESTAMP':'42'+RET,'PREVRANDAO':'44'+RET,'GASLIMIT':'45'+RET,'CHAINID':'46'+RET,
 'BASEFEE':'48'+RET,'BLOBBASEFEE':'4a'+RET,'ORIGIN':'32'+RET,'SELFBALANCE':'47'+RET,'BALANCE_CALLER':'3331'+RET,
 'BLOCKHASH_prev':'60014303 40'.replace(' ','')+RET,'GASPRICE':'3a'+RET,
 'CALLVALUE':'34'+RET,
}
def run(cid,delay=0.15):
    n=N[cid]; url=n['rpc']; pm=n['poolManager']; T='0x'+'00'*19+'42'
    blk=rpc(url,'eth_blockNumber',[]).get('result'); res={'block':blk}
    for k,c in PROG.items():
        r=rpc(url,'eth_call',[{'from':pm,'to':T,'data':'0x'},'latest',{T:{'code':'0x'+c}}])
        res[k]=r.get('result', 'ERR:'+json.dumps(r.get('error',r))[:200])
        time.sleep(delay)
    return res
if __name__=='__main__':
    cids=[int(x) for x in sys.argv[1:]] or list(N)
    out={}
    for cid in cids:
        out[cid]=run(cid); print(cid,N[cid]['name'],json.dumps(out[cid])[:700],flush=True)
    json.dump(out,open('raw/opcode_probe_%s.json'%('_'.join(map(str,cids))[:40]),'w'),indent=1)
