import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); cid=137; url=N[cid]['rpc']; pm=N[cid]['poolManager']
M='0x0000000000000000000000000000000000001010'; blk=rpc(url,'eth_blockNumber',[])['result']
ex='0x'+'11'*20; permit2='0x000000000022D473030F116dDEE9F6B43aC78BA3'
def amt(x): return hex(x)[2:].rjust(64,'0')
out={'block':blk}
for k,to in [('EOA',ex),('permit2_noreceive',permit2),('zero',  '0x'+'00'*20),('self_PM',pm),('M_itself',M)]:
    out['transfer_1_PM_to_'+k]=call(cid,M,'0xa9059cbb'+pad(to)+amt(1),frm=pm,block=blk)
    out['transfer_0_PM_to_'+k]=call(cid,M,'0xa9059cbb'+pad(to)+amt(0),frm=pm,block=blk)
out['transfer_1_PM_to_EOA_with_value1']=call(cid,M,'0xa9059cbb'+pad(ex)+amt(1),frm=pm,value='0x1',block=blk)
out['transfer_more_than_balance']=call(cid,M,'0xa9059cbb'+pad(ex)+amt(2**100),frm=pm,block=blk)
out['balanceOf_PM']=call(cid,M,SEL['balanceOf']+pad(pm),block=blk); out['native_PM']=bal(cid,pm,blk)
out['balanceOf_permit2']=call(cid,M,SEL['balanceOf']+pad(permit2),block=blk); out['native_permit2']=bal(cid,permit2,blk)
out['balanceOf_M_with_value']=call(cid,M,SEL['balanceOf']+pad(pm),frm=pm,value='0x1',block=blk)
print(json.dumps(out,indent=1))
json.dump(out,open('raw/polygon_mrc20_calls.json','w'),indent=1)
