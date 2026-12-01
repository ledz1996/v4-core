import json,sys,urllib.request,concurrent.futures as cf
C={1:['https://rpc.mevblocker.io','https://eth.drpc.org'],10:['https://optimism-rpc.publicnode.com','https://optimism.drpc.org'],8453:['https://base-rpc.publicnode.com','https://base.drpc.org'],
130:['https://unichain-rpc.publicnode.com','https://unichain.drpc.org'],7777777:['https://zora.drpc.org'],480:['https://worldchain.drpc.org','https://480.rpc.thirdweb.com'],
57073:['https://ink-rpc.publicnode.com','https://rpc-qnd.inkonchain.com','https://ink.drpc.org'],1868:['https://soneium-rpc.publicnode.com','https://soneium.drpc.org'],42220:['https://celo-rpc.publicnode.com','https://celo.drpc.org'],
196:['https://xlayerrpc.okx.com','https://xlayer.drpc.org'],42161:['https://arbitrum-one-rpc.publicnode.com','https://arbitrum.drpc.org'],4663:['https://4663.rpc.thirdweb.com'],99901:['https://99901.rpc.thirdweb.com'],
137:['https://polygon.drpc.org','https://polygon-rpc.com'],56:['https://bsc-rpc.publicnode.com','https://bsc.drpc.org'],43114:['https://avalanche-c-chain-rpc.publicnode.com','https://avalanche.drpc.org'],
143:['https://rpc1.monad.xyz','https://rpc3.monad.xyz','https://monad-mainnet.drpc.org'],4326:['https://megaeth.drpc.org','https://4326.rpc.thirdweb.com'],4217:['https://4217.rpc.thirdweb.com'],5042:['https://5042.rpc.thirdweb.com'],999:['https://rpc.hypurrscan.io','https://hyperliquid.drpc.org']}
def rpc(u,m,p=[]):
    r=urllib.request.Request(u,json.dumps({'jsonrpc':'2.0','id':1,'method':m,'params':p}).encode(),{'Content-Type':'application/json','User-Agent':'rpc-client'})
    return json.load(urllib.request.urlopen(r,timeout=20))
def t(cid,u):
    try:
        c=int(rpc(u,'eth_chainId')['result'],16); v=rpc(u,'web3_clientVersion').get('result','?')
        x=rpc(u,'eth_call',[{'data':'0x6001600204600052602060' + '00f3'},'latest'])
        return cid,u,c==cid,v,x.get('result',x.get('error'))
    except Exception as e: return cid,u,False,str(e)[:60],None
nets=json.load(open('../../../state/networks.json'))['networks']
jobs=[(n['chainId'],u) for n in nets for u in C.get(n['chainId'],[])+[n['rpc']]]
with cf.ThreadPoolExecutor(20) as ex:
    for r in ex.map(lambda a:t(*a),jobs): print(r)
