import sys,json,time
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load()
T='0x'+'00'*19+'43'; D='0x'+'00'*19+'44'
out={}
for cid,n in N.items():
    url=n['rpc']; pm=n['poolManager']
    # also test CALL-from-contract path: T2 calls T (so delegate resolved by CALL opcode) 
    T2='0x'+'00'*19+'45'
    # T2: CALL(gas, T, 0,0,0,0,32) then return mem[0:32]
    t2code='602060005f5f5f73'+T[2:]+'5af150'+'60206000f3'
    ov={T:{'code':'0xef0100'+D[2:]},D:{'code':'0x602a5f5260205ff3'},T2:{'code':'0x'+'60205f5f5f5f73'+T[2:]+'5af1505f5160205ff3'.replace('5f5160205ff3','60205ff3')}}
    # simpler: T2 code = PUSH1 0x20 PUSH0 PUSH0 PUSH0 PUSH0 PUSH20 T GAS CALL POP PUSH1 0x20 PUSH0 RETURN
    code='6020 5f 5f 5f 5f 73'.replace(' ','')+T[2:]+'5a f1 50 6020 5f f3'.replace(' ','')
    ov[T2]={'code':'0x'+code}
    r=rpc(url,'eth_call',[{'from':pm,'to':T2,'data':'0x'},'latest',ov])
    out[cid]=r.get('result','ERR:'+json.dumps(r.get('error',r))[:150]); print(cid,n['name'],out[cid][-12:] if out[cid].startswith('0x') else out[cid],flush=True)
    time.sleep(0.2)
json.dump(out,open('raw/eip7702_designator_probe.json','w'),indent=1)
