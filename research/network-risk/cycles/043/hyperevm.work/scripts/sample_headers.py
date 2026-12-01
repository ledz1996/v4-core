#!/usr/bin/env python3
# Sparse sample of headers over a long range; recompute each hash; report base fee spread.
import json,sys,time,urllib.request,os,statistics
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import importlib.util
spec=importlib.util.spec_from_file_location('headers_mod',os.path.join(os.path.dirname(os.path.abspath(__file__)),'headers_lib.py'))
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
ep=sys.argv[1]; lo=int(sys.argv[2]); hi=int(sys.argv[3]); n=int(sys.argv[4])
nums=[lo+(hi-lo)*i//(n-1) for i in range(n)]
hs={}
for i in range(0,len(nums),16):
    body=[{'jsonrpc':'2.0','id':x,'method':'eth_getBlockByNumber','params':[hex(x),False]} for x in nums[i:i+16]]
    r=None
    for k in range(6):
        try:
            r=m.post(ep,body)
            if isinstance(r,list) and len(r)==len(body) and all(x.get('result') for x in r): break
            r=None
        except Exception: r=None
        time.sleep(6)
    if r is None: print('fail',nums[i]); continue
    for x in r: hs[x['id']]=x['result']
    time.sleep(0.4)
json.dump(hs,open(f'raw/headers-sample-{lo}-{hi}-{n}.json','w'))
ok=sum(1 for h in hs.values() if m.header_hash(h)==h['hash'])
fees=sorted((int(h['baseFeePerGas'],16),k) for k,h in hs.items())
f=[x for x,_ in fees]
print('sampled',len(hs),'hash ok',ok,'min',fees[0],'p5',f[len(f)//20],'median',int(statistics.median(f)),'max',fees[-1])
print('below 17241379 wei (58,000 gas under 1e12 wei):',sum(1 for x in f if x<17241379),'below 10638297 (94,000 gas under 1e12):',sum(1 for x in f if x<10638297))
print('gas limits',sorted(set(int(h['gasLimit'],16) for h in hs.values())))
