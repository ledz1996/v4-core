import sys,json,hashlib
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); out={}
def probe(cid,addrs,label):
    url=N[cid]['rpc']; pm=N[cid]['poolManager']; blk=rpc(url,'eth_blockNumber',[])['result']
    res={'block':blk,'pm':pm,'native(PM)':bal(cid,pm,blk)}
    for a in addrs:
        c=rpc(url,'eth_getCode',[a,blk]).get('result','ERR')
        d={'codelen':(len(c)-2)//2 if c.startswith('0x') else c,'codesha':hashlib.sha256(bytes.fromhex(c[2:])).hexdigest()[:16] if c.startswith('0x') and len(c)>2 else None}
        for k in ['name','symbol','decimals','totalSupply']: d[k]=call(cid,a,SEL[k],block=blk)
        d['balanceOf(PM)']=call(cid,a,SEL['balanceOf']+pad(pm),block=blk)
        d['native(a)']=bal(cid,a,blk)
        res[a]=d
    out[label]=res; print(label,json.dumps(res,indent=1))
probe(42220,['0x471EcE3750Da237f93B8E339c536989b8978a438','0x00000000000000000000000000000000000000fd','0x00000000000000000000000000000000000000fe','0x15F344b9E6c3Cb6F0376A36A64928b13F62C6276','0x4200000000000000000000000000000000000006'],'celo')
probe(137,['0x0000000000000000000000000000000000001010','0x0000000000000000000000000000000000001001','0x0000000000000000000000000000000000001000','0x0000000000000000000000000000000000001002'],'polygon')
json.dump(out,open('raw/celo_polygon_probe.json','w'),indent=1)
