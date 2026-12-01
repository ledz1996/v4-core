import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); cid=4217; url=N[cid]['rpc']; pm=N[cid]['poolManager']
blk=rpc(url,'eth_blockNumber',[])['result']; out={'block':blk}
T='0x'+'00'*19+'42'
code='0x33315f5260205ff3'  # CALLER BALANCE PUSH0 MSTORE PUSH1 20 PUSH0 RETURN
for name,c in [('balance(caller=PM)',code),('selfbalance','0x475f5260205ff3')]:
    r=rpc(url,'eth_call',[{'from':pm,'to':T,'data':'0x'},blk,{T:{'code':c}}]); out[name]=r.get('result',r.get('error'))
print(json.dumps(out,indent=1)); json.dump(out,open('raw/tempo_balance_opcode.json','w'),indent=1)
