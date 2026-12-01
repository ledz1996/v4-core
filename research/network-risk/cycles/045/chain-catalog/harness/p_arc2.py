import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); cid=5042; url=N[cid]['rpc']; pm=N[cid]['poolManager']
blk=rpc(url,'eth_blockNumber',[])['result']; out={'block':blk}
F='0x3600000000000000000000000000000000000000'
ex='0x'+'11'*20; ex2='0x'+'22'*20
nat=int(bal(cid,pm,blk),16); out['native_PM_dec']=nat; out['face_bal_PM']=int(call(cid,F,SEL['balanceOf']+pad(pm),block=blk),16); out['native_div_1e12']=nat//10**12
for k,(to,val) in {'PM->ex value1':(ex,'0x1'),'PM->ex value0':(ex,'0x0'),'PM->face value1':(F,'0x1'),'PM->PM value1':(pm,'0x1')}.items():
    r=rpc(url,'eth_call',[{'from':pm,'to':to,'value':val},blk]); out[k]=r.get('result',r.get('error'))
# a funded non-PM sender: the face contract itself / permit2 not funded; use the CREATE2 factory? use USDC face with big balance holder?
for k,(fr,to,val) in {'face->ex value1':(F,ex,'0x1'),'ex->ex2 value0':(ex,ex2,'0x0')}.items():
    r=rpc(url,'eth_call',[{'from':fr,'to':to,'value':val},blk]); out[k]=r.get('result',r.get('error'))
# PM native balance of 'ex'
out['native_ex']=bal(cid,ex,blk)
# a second PM-like sender: any other contract with funds? try Gateway wallet
print(json.dumps(out,indent=1)); json.dump(out,open('raw/arc_blocked.json','w'),indent=1)
