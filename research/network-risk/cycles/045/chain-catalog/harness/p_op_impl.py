import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); out={}
IMPL='0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc'
names={0x07:'L2CrossDomainMessenger',0x0f:'GasPriceOracle',0x10:'L2StandardBridge',0x11:'SequencerFeeVault',0x13:'OptimismMintableERC20Factory',0x14:'L1BlockNumber?',0x15:'L1Block',0x16:'L2ToL1MessagePasser',0x17:'L2ERC721Bridge',0x18:'OptimismMintableERC721Factory',0x19:'BaseFeeVault',0x1a:'L1FeeVault',0x20:'SchemaRegistry',0x21:'EAS',0x22:'CrossL2Inbox',0x23:'L2ToL2CrossDomainMessenger',0x24:'SuperchainETHBridge',0x25:'ETHLiquidity',0x26:'SuperchainTokenBridge',0x29:'NativeAssetLiquidity',0x2a:'LiquidityController',0x42:'GovernanceToken',0x06:'WETH'}
for cid in [10,8453,130,7777777,480,57073,1868,42220,196]:
    url=N[cid]['rpc']; blk=rpc(url,'eth_blockNumber',[])['result']; r={'block':blk}
    for a,nm in names.items():
        ad='0x%040x'%(0x4200000000000000000000000000000000000000+a)
        v=rpc(url,'eth_getStorageAt',[ad,IMPL,blk]).get('result','ERR')
        r[nm+'@'+ad[-2:]]=v[-40:] if v.startswith('0x') else v
    # liquidity controller / native asset liquidity extra calls
    LC='0x420000000000000000000000000000000000002a'
    r['LC.gasPayingTokenName']=call(cid,LC,'0x'+'' ,block=blk)[:50]  # placeholder
    out[cid]=r; print(cid,{k:v for k,v in r.items() if v not in ('0000000000000000000000000000000000000000',)},flush=True)
json.dump(out,open('raw/op_predeploy_impl.json','w'),indent=1)
