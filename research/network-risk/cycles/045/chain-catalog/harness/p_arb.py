import sys,json,hashlib
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); out={}
def amt(x): return hex(x)[2:].rjust(64,'0')
ex='0x'+'11'*20
for cid in [42161,4663,99901]:
    url=N[cid]['rpc']; pm=N[cid]['poolManager']; blk=rpc(url,'eth_blockNumber',[])['result']
    r={'block':blk,'native_PM':bal(cid,pm,blk)}
    r['ArbSys.arbOSVersion']=call(cid,'0x0000000000000000000000000000000000000064','0x051038f2',block=blk)
    r['ArbSys.arbChainID']=call(cid,'0x0000000000000000000000000000000000000064','0xd127f54a',block=blk)
    r['ArbInfo.getBalance(PM)']=call(cid,'0x0000000000000000000000000000000000000065','0xf8b2cb4f'+pad(pm),block=blk)
    r['ArbOwnerPublic.getNetworkFeeAccount']=call(cid,'0x000000000000000000000000000000000000006b','0x2d9125e9',block=blk)
    r['ArbOwnerPublic.getInfraFeeAccount']=call(cid,'0x000000000000000000000000000000000000006b','0xee95a824',block=blk)
    for a in range(0x64,0x75):
        ad='0x%040x'%a
        c=rpc(url,'eth_getCode',[ad,blk]).get('result','ERR')
        b=call(cid,ad,SEL['balanceOf']+pad(pm),block=blk)[:120]
        t=call(cid,ad,'0xa9059cbb'+pad(ex)+amt(0),frm=pm,block=blk)[:120]
        r['0x%x'%a]={'code':c[:20]+'..len'+str((len(c)-2)//2),'balanceOf':b,'transfer0':t}
    out[cid]=r; print(cid,json.dumps(r)[:600],flush=True)
json.dump(out,open('raw/arbitrum_probe.json','w'),indent=1)
