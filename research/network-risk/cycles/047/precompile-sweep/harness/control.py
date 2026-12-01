import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/047/precompile-sweep/harness')
from lib import *
cid=1; pm=NET[cid]['poolManager']
USDC='0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48'; WETH='0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2'
t=[USDC,WETH,RECIP,addr(1),addr(4),addr(0x100)]
r=ecall(cid,pm,enc_run(t,RECIP,[],300000),DRIVER,tag='control')
print(json.dumps(r)[:300])
