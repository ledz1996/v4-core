import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); out={}
def amt(x): return hex(x)[2:].rjust(64,'0')
ex='0x'+'11'*20
for cid in [10,8453,130]:
    url=N[cid]['rpc']; pm=N[cid]['poolManager']; blk=rpc(url,'eth_blockNumber',[])['result']; r={'block':blk}
    for a in [0x50,0x29,0x24]:
        ad='0x%040x'%(0x4200000000000000000000000000000000000000+a)
        r[ad]={'impl_slot':rpc(url,'eth_getStorageAt',[ad,'0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc',blk])['result'],
         'balanceOf(PM)':call(cid,ad,SEL['balanceOf']+pad(pm),block=blk)[:100],
         'transfer1_fromPM':call(cid,ad,'0xa9059cbb'+pad(ex)+amt(1),frm=pm,block=blk)[:100],
         'empty_with_value':call(cid,ad,'0x',frm=pm,value='0x1',block=blk)[:100]}
    out[cid]=r; print(cid,json.dumps(r,indent=1))
json.dump(out,open('raw/op_unset_proxy_calls.json','w'),indent=1)
