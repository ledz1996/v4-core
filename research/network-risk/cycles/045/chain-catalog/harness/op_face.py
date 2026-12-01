import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); out={}
DEAD='0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000'; W='0x4200000000000000000000000000000000000006'
for cid in [10,7777777,8453,130,480,57073,1868,42220,196]:
    n=N[cid]; pm=n['poolManager']; r={}
    for a in [DEAD,W]:
        d={}
        for k in ['name','symbol','decimals','totalSupply']: d[k]=call(cid,a,SEL[k])
        d['balanceOf(PM)']=call(cid,a,SEL['balanceOf']+pad(pm))
        d['native(PM)']=bal(cid,pm)
        d['native(a)']=bal(cid,a)
        r[a]=d
    out[cid]=r; print(cid,json.dumps(r)[:1500])
json.dump(out,open('raw/op_face_calls.json','w'),indent=1)
