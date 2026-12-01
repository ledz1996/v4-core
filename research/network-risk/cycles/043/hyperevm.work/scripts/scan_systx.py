#!/usr/bin/env python3
# Scan eth_getSystemTxsByBlockNumber over a block range and keep native transfers
# (sender 0x2222..., empty input). Output: raw/systx-<start>-<end>.json
import json,sys,time,urllib.request
EPS=['https://hyperliquid-json-rpc.stakely.io','https://rpc.hypurrscan.io']
def post(url,body):
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'content-type':'application/json','user-agent':'curl/8'})
    with urllib.request.urlopen(req,timeout=60) as r: return json.loads(r.read())
start,end=int(sys.argv[1]),int(sys.argv[2])
out=[];n_all=0;fails=0
b=start;i=0
while b<=end:
    hi=min(end,b+19)
    body=[{'jsonrpc':'2.0','id':x,'method':'eth_getSystemTxsByBlockNumber','params':[hex(x)]} for x in range(b,hi+1)]
    ok=False
    for k in range(6):
        ep=EPS[(i+k)%len(EPS)]
        try:
            r=post(ep,body)
            if isinstance(r,list) and len(r)==len(body) and all('result' in x for x in r):
                ok=True;break
        except Exception as e:
            pass
        time.sleep(1.5)
    if not ok:
        fails+=1; print('fail',b,file=sys.stderr); b=hi+1; continue
    for x in r:
        for t in x['result']:
            n_all+=1
            if t['input']=='0x' and t['from']=='0x2222222222222222222222222222222222222222':
                out.append({'block':int(t['blockNumber'],16),'to':t['to'],'value':int(t['value'],16),'gas':int(t['gas'],16),'hash':t['hash'],'nonce':int(t['nonce'],16)})
    b=hi+1;i+=1
    time.sleep(0.1)
json.dump({'start':start,'end':end,'systemTxs':n_all,'failedBatches':fails,'native':out},open(f'raw/systx-{start}-{end}.json','w'))
print(start,end,'system txs',n_all,'native',len(out),'failed batches',fails)
