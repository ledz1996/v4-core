import sys, json, time, urllib.request, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe, nets, evm
ex = evm.ExactOps()
calls = [('mulDiv',[2**200+12345, 2**150+999, 2**128+7]),('compress',[-61,60]),('getSqrtPriceAtTick',[-887272]),('mulDiv',[1,1,0]),('addDelta',[0,-1])]
want = [probe.model(n,a,ex) for n,a in calls]
body = [probe.rpc_body(n,a,rid=i) for i,(n,a) in enumerate(calls)]
data = json.dumps(body).encode()
out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'raw', 'preflight')
for name, short, eng in nets.GO:
    req = urllib.request.Request(nets.url(name), data=data, headers={'content-type':'application/json','user-agent':'rpc-probe/1.0'})
    t=time.time()
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            raw = r.read()
        open(os.path.join(out_dir, '%s_batch5.json'%short),'wb').write(raw)
        j = json.loads(raw)
        if isinstance(j, dict): print(short, 'non-batch answer', str(j)[:300]); continue
        j.sort(key=lambda x:x.get('id',0))
        res=[]
        for x,w in zip(j,want):
            if 'result' in x: got=('return', x['result'][2:])
            else:
                d = x['error'].get('data')
                got=('revert', d[2:] if isinstance(d,str) else 'ERR:'+json.dumps(x['error'])[:120])
            res.append('OK' if got==w else 'DIFF %s vs %s'%(got,w))
        print(short, round(time.time()-t,2),'s', res)
    except Exception as e:
        print(short, 'ERR', repr(e)[:300])
