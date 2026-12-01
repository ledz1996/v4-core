import sys,json,subprocess
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
def sig(s): return subprocess.check_output(['cast','sig',s]).decode().strip()
N=load(); cid=196; url=N[cid]['rpc']; pm=N[cid]['poolManager']; blk=rpc(url,'eth_blockNumber',[])['result']
LC='0x420000000000000000000000000000000000002a'; NAL='0x4200000000000000000000000000000000000029'
out={'block':blk}
for k in ['gasPayingTokenName()','gasPayingTokenSymbol()','owner()','version()']: out['LC.'+k]=call(cid,LC,sig(k),block=blk)
out['LC.minters(PM)']=call(cid,LC,sig('minters(address)')+pad(pm),block=blk)
out['NAL.version()']=call(cid,NAL,sig('version()'),block=blk)
out['native(NAL)']=bal(cid,NAL,blk)
for a in ['0xe538905cf8410324e03A5A23C1c177a474D59b2b']:
    c=rpc(url,'eth_getCode',[a,blk])['result']; out['code_'+a]=(len(c)-2)//2
    for k in ['name','symbol','decimals','totalSupply']: out[a+'.'+k]=call(cid,a,SEL[k],block=blk)[:140]
    out[a+'.balanceOf(PM)']=call(cid,a,SEL['balanceOf']+pad(pm),block=blk); out['native_PM']=bal(cid,pm,blk)
print(json.dumps(out,indent=1)); json.dump(out,open('raw/xlayer_probe.json','w'),indent=1)
