import sys,json,hashlib
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); cid=999; url=N[cid]['rpc']; pm=N[cid]['poolManager']
blk=rpc(url,'eth_blockNumber',[])['result']; out={'block':blk,'pm':pm,'native_PM':bal(cid,pm,blk)}
def amt(x): return hex(x)[2:].rjust(64,'0')
ex='0x'+'11'*20
addrs=['0x2222222222222222222222222222222222222222','0x3333333333333333333333333333333333333333','0x20000000000000000000000000000000000000c8','0x2000000000000000000000000000000000000000','0x2000000000000000000000000000000000000001','0x0000000000000000000000000000000000000800','0x0000000000000000000000000000000000000801','0x0000000000000000000000000000000000000807','0x000000000000000000000000000000000000080d','0x0000000000000000000000000000000000000810','0x5555555555555555555555555555555555555555']
for a in addrs:
    d={}
    c=rpc(url,'eth_getCode',[a,blk]).get('result','ERR'); d['codelen']=(len(c)-2)//2 if c.startswith('0x') else c
    if d['codelen'] and d['codelen']!=0: d['codesha']=hashlib.sha256(bytes.fromhex(c[2:])).hexdigest()[:16]
    d['native']=bal(cid,a,blk)
    d['balanceOf(PM)']=call(cid,a,SEL['balanceOf']+pad(pm),block=blk)[:160]
    d['transfer0_fromPM']=call(cid,a,'0xa9059cbb'+pad(ex)+amt(0),frm=pm,block=blk)[:160]
    d['transfer1_fromPM']=call(cid,a,'0xa9059cbb'+pad(ex)+amt(1),frm=pm,block=blk)[:160]
    d['empty_call_with_value']=call(cid,a,'0x',frm=pm,value='0x1',block=blk)[:160]
    out[a]=d
print(json.dumps(out,indent=1)); json.dump(out,open('raw/hyperevm_probe.json','w'),indent=1)
