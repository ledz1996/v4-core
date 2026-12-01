#!/usr/bin/env python3
# For each native system transfer found by scan_systx.py: code length of the recipient and the
# receipt status served by a nanoreth replica (which lists system transactions in block receipts).
import json,sys,time,urllib.request,collections
A='https://rpc.hyperlend.finance/archive'; B='https://rpc.purroofgroup.com'; S='https://hyperliquid-json-rpc.stakely.io'
def post(ep,body):
    for k in range(6):
        try:
            req=urllib.request.Request(ep,data=json.dumps(body).encode(),headers={'content-type':'application/json','user-agent':'curl/8'})
            with urllib.request.urlopen(req,timeout=60) as r:
                x=json.loads(r.read())
            if isinstance(x,list) and len(x)==len(body): return x
        except Exception as e: pass
        time.sleep(4)
    raise SystemExit('rpc failed')
nat=[]
for f in sys.argv[1:]:
    nat+=json.load(open(f))['native']
tos=sorted(set(t['to'] for t in nat))
code={}
for i in range(0,len(tos),20):
    r=post(S,[{'jsonrpc':'2.0','id':j,'method':'eth_getCode','params':[tos[i+j],'latest']} for j in range(len(tos[i:i+20]))])
    for x in r: code[tos[i+x['id']]]=x['result']
    time.sleep(0.3)
withcode=[t for t in nat if len(code[t['to']])>2]
print('native transfers',len(nat),'unique recipients',len(tos),'recipients with code',sum(1 for t in tos if len(code[t])>2),'transfers to code',len(withcode))
print('gas limits',collections.Counter(t['gas'] for t in nat))
rows=[]
for t in withcode:
    out={}
    for tag,ep in (('A',A),('B',B)):
        r=post(ep,[{'jsonrpc':'2.0','id':0,'method':'eth_getBlockReceipts','params':[hex(t['block'])]},{'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[t['to'],hex(t['block']-1)]},{'jsonrpc':'2.0','id':2,'method':'eth_getBalance','params':[t['to'],hex(t['block'])]}])
        r={x['id']:x for x in r}
        recs=[x for x in r[0]['result'] if x['from']=='0x2222222222222222222222222222222222222222' and (x['to'] or '').lower()==t['to'].lower()]
        out[tag]={'status':[x['status'] for x in recs],'gasUsed':[int(x['gasUsed'],16) for x in recs],'logs':[len(x['logs']) for x in recs],'balBefore':int(r[1]['result'],16),'balAfter':int(r[2]['result'],16)}
        time.sleep(0.3)
    c=code[t['to']]
    rows.append({'block':t['block'],'to':t['to'],'value':t['value'],'gas':t['gas'],'codeLen':(len(c)-2)//2,'codePrefix':c[:50],'A':out['A'],'B':out['B']})
    print(t['block'],t['to'],t['value'],'codeLen',(len(c)-2)//2,c[:16],'A',out['A'],'B same' if out['A']==out['B'] else out['B'])
json.dump({'scan':sys.argv[1:],'rows':rows,'codeLens':{k:(len(v)-2)//2 for k,v in code.items()}},open('raw/systx-status.json','w'),indent=0)
