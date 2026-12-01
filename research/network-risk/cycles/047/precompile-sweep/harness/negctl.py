import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/047/precompile-sweep/harness')
from lib import *
cid=1; pm=NET[cid]['poolManager']
code=lambda n: json.load(open(W+'/tree/out/Mocks.sol/%s.json'%n))['deployedBytecode']['object'].replace('0x','')
USDC='0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48'
M={'NoopToken':addr(0xbad001),'NativeFace':addr(0xbad002)}
res={}
for name,t,extra in [('USDC (real ERC-20, PM balance known)',USDC,None),('no-code address',addr(0xbad0ff),None)]+[('PLANT '+k,v,{v:{'code':'0x'+code(k)}}) for k,v in M.items()]:
    r=ecall(cid,pm,enc_run([t],RECIP,[],300000),DRIVER,value=1,tag='negctl-'+name,extra_over=extra)
    d=parse(dec_arr2(r['result'])[0],0); c=classify(d)
    res[name]={'balanceOf_PM':c['balanceOf_PM'],'balanceOf_reverts':c['balanceOf_reverts'],'flags':c['flags'],'notes':c['notes'],'transfers_succeed':[x['pm_concludes_success'] for x in c['transfers']]}
    print(name,json.dumps(res[name]))
json.dump(res,open(W+'/results/negative_control_classifier.json','w'),indent=1)
