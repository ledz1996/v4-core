import sys,json,hashlib
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); cid=4217; url=N[cid]['rpc']; pm=N[cid]['poolManager']
blk=rpc(url,'eth_blockNumber',[])['result']; out={'block':blk,'pm':pm}
out['native_PM']=bal(cid,pm,blk); out['native_zero']=bal(cid,'0x'+'00'*20,blk); out['native_rand']=bal(cid,'0x'+'11'*20,blk)
out['header']=rpc(url,'eth_getBlockByNumber',[blk,False]).get('result')
out['pmcode_len']=len(rpc(url,'eth_getCode',[pm,blk])['result'])//2-1
P='0x20c0000000000000000000000000000000000000'
c=rpc(url,'eth_getCode',[P,blk])['result']; out['pathUSD_code']=c[:100]+'...len'+str((len(c)-2)//2)
for k in ['name','symbol','decimals','totalSupply']: out['pathUSD_'+k]=call(cid,P,SEL[k],block=blk)
out['pathUSD_balanceOf_PM']=call(cid,P,SEL['balanceOf']+pad(pm),block=blk)
out['pathUSD_transfer0']=call(cid,P,'0xa9059cbb'+pad('0x'+'11'*20)+'0'*64,frm=pm,block=blk)
out['pathUSD_transfer1']=call(cid,P,'0xa9059cbb'+pad('0x'+'11'*20)+hex(1)[2:].rjust(64,'0'),frm=pm,block=blk)
print(json.dumps(out,indent=1)[:4500]); json.dump(out,open('raw/tempo_probe.json','w'),indent=1)
