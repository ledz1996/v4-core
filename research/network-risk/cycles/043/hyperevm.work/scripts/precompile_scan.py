#!/usr/bin/env python3
# Call balanceOf(PoolManager) and transfer(x,1) (from the PoolManager) on every precompile-range address.
import json,sys,time,urllib.request
PM='0x12d4fd9c5dedd00ab8a0bce2cf0167bbf94b6b1f'
ep,block,tag=sys.argv[1],sys.argv[2],sys.argv[3]
def post(body):
    req=urllib.request.Request(ep,data=json.dumps(body).encode(),headers={'content-type':'application/json','user-agent':'curl/8'})
    with urllib.request.urlopen(req,timeout=60) as r: return json.loads(r.read())
addrs=list(range(1,0x20))+[0x100]+list(range(0x7f0,0x900))
bal='0x70a08231'+PM[2:].rjust(64,'0')
tr='0xa9059cbb'+'00'*12+'c0ffee'*6+'00'*2+hex(1)[2:].rjust(64,'0')
res={}
for i in range(0,len(addrs),10):
    chunk=addrs[i:i+10]; body=[]
    for a in chunk:
        to='0x'+hex(a)[2:].rjust(40,'0')
        body.append({'jsonrpc':'2.0','id':a*2,'method':'eth_call','params':[{'to':to,'data':bal,'gas':'0x186a0'},block]})
        body.append({'jsonrpc':'2.0','id':a*2+1,'method':'eth_call','params':[{'from':PM,'to':to,'data':tr,'gas':'0x186a0'},block]})
    r=None
    for k in range(8):
        try:
            r=post(body)
            if isinstance(r,list) and len(r)==len(body): break
            r=None
        except Exception as e:
            r=None
        time.sleep(15)
    if r is None: print('fail',hex(chunk[0]),file=sys.stderr); continue
    for x in r:
        a=x['id']//2; kind='transfer' if x['id']%2 else 'balanceOf'
        res.setdefault(hex(a),{})[kind]=x.get('result',x.get('error'))
    time.sleep(float(sys.argv[4]) if len(sys.argv)>4 else 0.3)
json.dump({'endpoint':ep,'block':block,'results':res},open(f'raw/precompile-scan-{tag}.json','w'),indent=0)
from collections import Counter
c=Counter()
for a,v in res.items():
    for k,r in v.items():
        key=(k, r if isinstance(r,str) and len(r)<12 else (('ret%d'%((len(r)-2)//2)) if isinstance(r,str) else 'err:'+str(r.get('message'))[:60]))
        c[key]+=1
for k,v in sorted(c.items(),key=str): print(k,v)
for a,v in res.items():
    for k,r in v.items():
        if isinstance(r,str) and r!='0x': print(a,k,r[:200])
