import json,sys,urllib.request,time
d=json.load(open('/home/user/v4-core/research/network-risk/state/networks.json'))
out={}
for n in d['networks']:
    r={}
    for m,p in [('web3_clientVersion',[]),('eth_chainId',[]),('net_version',[])]:
        req=urllib.request.Request(n['rpc'],data=json.dumps({'jsonrpc':'2.0','id':1,'method':m,'params':p}).encode(),headers={'Content-Type':'application/json','User-Agent':'curl/8'})
        try:
            r[m]=json.loads(urllib.request.urlopen(req,timeout=20).read())
        except Exception as e:
            r[m]=str(e)[:150]
        time.sleep(0.4)
    out[n['name']]=r
    print(n['name'],json.dumps(r.get('web3_clientVersion'))[:200],flush=True)
json.dump(out,open('/home/user/v4-core/research/network-risk/cycles/047/engine-map/raw/clientVersion.rerun.json','w'),indent=1)
