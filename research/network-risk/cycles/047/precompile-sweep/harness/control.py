import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/047/precompile-sweep/harness')
from lib import *
cid=1; pm=NET[cid]['poolManager']
USDC='0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48'; WETH='0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2'
MISC=['0xd0e30db0','0xffffffffd0e30db0','0x2e1a7d4d'+w(0),'0x095ea7b3'+a(pm)+w(1),'0x23b872dd'+a(RECIP)+a(pm)+w(0)]
out={}
for name,t,val in (('USDC',USDC,1),('WETH',WETH,1),('nocode',RECIP,1),('precompile_identity_0x04',addr(4),1),('ecrecover_0x01',addr(1),1)):
    r=ecall(cid,pm,enc_run([t],RECIP,MISC,300000),DRIVER,value=val,tag='control-'+name)
    if 'result' not in r: print(name,r); continue
    d=parse(dec_arr2(r['result'])[0],len(MISC)); c=classify(d)
    out[name]=c
    print(name,'size',d['codesize'],'bal',c['balanceOf_PM'],'revert',c['balanceOf_reverts'],'native_pm0',d['native_pm0'])
    print('  xfer',[(x['to'],x['amount'],x['pm_concludes_success'],x['rds'],x['balanceOf_after']) for x in c['transfers']])
    print('  native',c['native_call'],'valid_hook',c['hook_valid'],c['hook_flags'],'unlock',c['unlock'])
    print('  flags',c['flags'])
json.dump(out,open(W+'/results/control_ethereum.json','w'),indent=1)
