import sys,json,hashlib,time
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); out={}
EPS={'EntryPoint v0.7':'0x0000000071727De22E5E9d8BAf0edAc6f37da032','EntryPoint v0.6':'0x5FF137D4b0FDCD49DcA30c7CF57E578a026d2789','EntryPoint v0.8':'0x4337084D9E255Ff0702461CF8895CE9E3b5Ff108','Multicall3':'0xcA11bde05977b3631167028862bE2a173976CA11'}
for cid,n in N.items():
    url=n['rpc']; blk=rpc(url,'eth_blockNumber',[]).get('result'); r={'block':blk}
    for k,a in EPS.items():
        c=rpc(url,'eth_getCode',[a,blk]).get('result','ERR')
        r[k]=((len(c)-2)//2) if c.startswith('0x') else c
        time.sleep(0.05)
    out[cid]=r; print(cid,n['name'],r,flush=True)
json.dump(out,open('raw/erc4337_entrypoints.json','w'),indent=1)
