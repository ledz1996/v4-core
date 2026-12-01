# Sample web3_clientVersion N times per endpoint to enumerate the backend clients behind each public RPC.
import json,urllib.request,time,collections,sys
W='/home/user/v4-core/research/network-risk/cycles/047/engine-map/'
N=int(sys.argv[1]) if len(sys.argv)>1 else 8
d=json.load(open('/home/user/v4-core/research/network-risk/state/networks.json'))
out={}
for n in d['networks']:
    c=collections.Counter()
    for i in range(N):
        req=urllib.request.Request(n['rpc'],data=json.dumps({'jsonrpc':'2.0','id':i,'method':'web3_clientVersion','params':[]}).encode(),headers={'Content-Type':'application/json','User-Agent':'curl/8'})
        try: r=json.loads(urllib.request.urlopen(req,timeout=20).read()); c[r.get('result') or json.dumps(r.get('error'))]+=1
        except Exception as e: c['ERR '+str(e)[:80]]+=1
        time.sleep(0.5)
    out[n['name']]={'rpc':n['rpc'],'samples':N,'versions':dict(c),'time':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
    print(n['name'],dict(c),flush=True)
json.dump(out,open(W+'raw/clientVersion.multi.json','w'),indent=1)
