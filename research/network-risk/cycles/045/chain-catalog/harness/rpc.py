import json,sys,os,ssl,urllib.request
NET={}
def load():
    d=json.load(open('/home/user/v4-core/research/network-risk/state/networks.json'))
    return {n['chainId']:n for n in d['networks']}
def rpc(url,method,params,timeout=30):
    req=urllib.request.Request(url,data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),headers={"Content-Type":"application/json","User-Agent":"curl/8"})
    ctx=ssl.create_default_context(cafile='/root/.ccr/ca-bundle.crt')
    try:
        r=urllib.request.urlopen(req,timeout=timeout,context=ctx)
        return json.loads(r.read())
    except Exception as e:
        return {"error":str(e)}
if __name__=="__main__":
    n=load()[int(sys.argv[1])]
    print(json.dumps(rpc(n['rpc'],sys.argv[2],json.loads(sys.argv[3]))))

def call(cid,to,data,frm=None,block='latest',value=None):
    n=load()[cid]
    p={"to":to,"data":data}
    if frm: p['from']=frm
    if value: p['value']=value
    r=rpc(n['rpc'],'eth_call',[p,block])
    return r.get('result', 'ERR:'+json.dumps(r.get('error',r)))
def bal(cid,a,block='latest'):
    r=rpc(load()[cid]['rpc'],'eth_getBalance',[a,block]); return r.get('result','ERR:'+json.dumps(r))
def pad(a): return a.lower().replace('0x','').rjust(64,'0')
SEL={'name':'0x06fdde03','symbol':'0x95d89b41','decimals':'0x313ce567','totalSupply':'0x18160ddd','balanceOf':'0x70a08231'}
