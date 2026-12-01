import sys,json,hashlib
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); cid=56; url=N[cid]['rpc']; pm=N[cid]['poolManager']
blk=rpc(url,'eth_blockNumber',[])['result']; out={'block':blk,'native_PM':bal(cid,pm,blk)}
def amt(x): return hex(x)[2:].rjust(64,'0')
ex='0x'+'11'*20
addrs=['0x%040x'%a for a in list(range(0x1000,0x100a))+list(range(0x2000,0x2008))+[0x100,0x101,0x102,0x103,0x104,0x105,0x106,0x107,0x108,0x109,0x10a,0x10b]]+['0xfffffffffffffffffffffffffffffffffffffffe']
for a in addrs:
    c=rpc(url,'eth_getCode',[a,blk]).get('result','ERR')
    d={'codelen':(len(c)-2)//2 if c.startswith('0x') else c}
    d['balanceOf']=call(cid,a,SEL['balanceOf']+pad(pm),block=blk)[:110]
    d['transfer0']=call(cid,a,'0xa9059cbb'+pad(ex)+amt(0),frm=pm,block=blk)[:110]
    d['value_empty']=call(cid,a,'0x',frm=pm,value='0x1',block=blk)[:110]
    d['native']=bal(cid,a,blk)
    out[a]=d
json.dump(out,open('raw/bsc_probe.json','w'),indent=1)
for a,d in out.items():
    if a.startswith('0x'): print(a[-4:],d['codelen'],'|',d['balanceOf'][:60],'|',d['transfer0'][:60],'|',d['value_empty'][:50],'|',d['native'])
