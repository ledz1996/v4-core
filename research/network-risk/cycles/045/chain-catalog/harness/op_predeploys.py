import sys,json,hashlib
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load()
out={}
for cid in [10,8453,130,7777777,480,57073,1868,42220,196]:
    n=N[cid]; url=n['rpc']; res={}
    bn=rpc(url,'eth_blockNumber',[])
    res['block']=bn.get('result',bn)
    if 'result' not in bn: out[cid]=res; print(cid,'ERR',bn); continue
    addrs=['0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000']+['0x42000000000000000000000000000000000000%02x'%i for i in range(0,0x70)]
    for a in addrs:
        r=rpc(url,'eth_getCode',[a,res['block']])
        c=r.get('result')
        if c is None: res[a]={'err':r}; 
        elif c!='0x': res[a]={'len':(len(c)-2)//2,'sha':hashlib.sha256(bytes.fromhex(c[2:])).hexdigest()[:16],'code':c if len(c)<400 else None}
    out[cid]=res; print(cid,res['block'],len([k for k in res if k.startswith('0x')]))
json.dump(out,open('raw/op_predeploy_code.json','w'),indent=1)
