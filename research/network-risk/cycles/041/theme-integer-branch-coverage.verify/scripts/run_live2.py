import json,sys,urllib.request,random,time,concurrent.futures as cf,hashlib
EP={1:'https://rpc.mevblocker.io',10:'https://optimism-rpc.publicnode.com',8453:'https://base-rpc.publicnode.com',130:'https://unichain-rpc.publicnode.com',7777777:'https://zora.drpc.org',
480:'https://worldchain-mainnet.g.alchemy.com/public',57073:'https://rpc-qnd.inkonchain.com',1868:'https://soneium-rpc.publicnode.com',42220:'https://celo-rpc.publicnode.com',196:'https://xlayerrpc.okx.com',
42161:'https://arbitrum-one-rpc.publicnode.com',4663:'https://rpc.mainnet.chain.robinhood.com',99901:'https://rpc.elysium.kinetiq.xyz',137:'https://polygon.drpc.org',56:'https://bsc-rpc.publicnode.com',
43114:'https://avalanche-c-chain-rpc.publicnode.com',143:'https://rpc1.monad.xyz',4326:'https://megaeth.drpc.org',4217:'https://rpc.mainnet.tempo.xyz',5042:'https://5042.rpc.thirdweb.com',999:'https://rpc.hypurrscan.io'}
OPC={'DIV':0x04,'MOD':0x06,'MULMOD':0x09}
def rpc(u,m,p=[]):
    for a in range(6):
        try:
            r=urllib.request.Request(u,json.dumps({'jsonrpc':'2.0','id':1,'method':m,'params':p}).encode(),{'Content-Type':'application/json','User-Agent':'rpc-client'})
            return json.load(urllib.request.urlopen(r,timeout=40))
        except Exception as e: err=e; time.sleep(2+3*a)
    return {'error':str(err)}
def code(vs):
    c=bytearray()
    for i,v in enumerate(vs):
        for a in reversed(v['args']): c+=b'\x7f'+int(a,16).to_bytes(32,'big')
        c+=bytes([OPC[v['op']]])+b'\x61'+(32*i).to_bytes(2,'big')+b'\x52'
    c+=b'\x61'+(32*len(vs)).to_bytes(2,'big')+b'\x60\x00\xf3'
    return '0x'+c.hex()
def exp(v):
    a=[int(x,16) for x in v['args']]
    if v['op']=='DIV': return a[0]//a[1] if a[1] else 0
    if v['op']=='MOD': return a[0]%a[1] if a[1] else 0
    return (a[0]*a[1])%a[2] if a[2] else 0
V=json.load(open(sys.argv[1]))['vectors']
rng=random.Random(4142)
ab=[v for v in V if any(e[2] for e in v['ev'])]; rest=[v for v in V if not any(e[2] for e in v['ev'])]
sel=ab+rng.sample(rest,2500); 
BS=110; batches=[sel[i:i+BS] for i in range(0,len(sel),BS)]
def runnet(cid):
    u=EP[cid]; out={'chainId':cid,'endpoint':u,'v0':rpc(u,'web3_clientVersion').get('result'),'b0':rpc(u,'eth_getBlockByNumber',['latest',False]).get('result',{})}
    out['b0']={k:out['b0'].get(k) for k in('number','hash')} if out['b0'] else None
    diff=[];n=0;errs=[]
    for b in batches:
        r=rpc(u,'eth_call',[(lambda o:(o.update({'gas':G}) if G!='none' else None) or o)({'data':code(b)}),'latest'])
        if 'result' not in r or len(r['result'])!=2+64*len(b): errs.append(str(r.get('error'))[:200]); continue
        res=r['result'][2:]
        for i,v in enumerate(b):
            n+=1; got=int(res[64*i:64*i+64],16)
            if got!=exp(v): diff.append({'v':v,'got':hex(got)})
    b1=rpc(u,'eth_getBlockByNumber',['latest',False]).get('result',{})
    out.update({'v1':rpc(u,'web3_clientVersion').get('result'),'b1':{k:b1.get(k) for k in('number','hash')} if b1 else None,'checked':n,'differ':diff,'errors':errs})
    return out
EP.update({int(k):v for k,v in json.loads(sys.argv[3]).items()}); G=sys.argv[4]
with cf.ThreadPoolExecutor(21) as ex: res=list(ex.map(runnet,sorted(int(k) for k in json.loads(sys.argv[3]))))
json.dump({'selected':len(sel),'addbackVectors':len(ab),'results':res},open(sys.argv[2],'w'),indent=1)
for r in res: print(r['chainId'],r['endpoint'],r['v0'],r['v0']==r['v1'],r['b0'] and int(r['b0']['number'],16),'checked',r['checked'],'differ',len(r['differ']),'errs',len(r['errors']),r['errors'][:1])
