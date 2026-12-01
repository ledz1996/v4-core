# Stage B: probe every enumerated target as the PoolManager (driver code at the PoolManager address).
import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/047/precompile-sweep/harness')
from lib import *
def misc(pm):
    return ['0xffffffffd0e30db0','0xd0e30db0','0x2e1a7d4d'+w(1),'0x095ea7b3'+a(RECIP)+w(1),
            '0x23b872dd'+a(pm)+a(RECIP)+w(1),'0x23b872dd'+a(RECIP)+a(pm)+w(0),'0x40c10f19'+a(pm)+w(1),'0x42966c68'+w(1)]
GCAP=250000
def probe(cid,targets,tag):
    pm=NET[cid]['poolManager']; M=misc(pm)
    if cid==4217: r=ecall(cid,pm,enc_run(targets,RECIP,M,GCAP+(1<<200)),DRIVER,value=0,tag=tag,feed=True)  # RPC refuses eth_call value on Tempo
    else: r=ecall(cid,pm,enc_run(targets,RECIP,M,GCAP),DRIVER,value=1,tag=tag)
    if 'result' not in r: return None,r
    return [parse(x,len(M)) for x in dec_arr2(r['result'])],None
def run(cid,extra=()):
    st=json.load(open(W+'/results/stageA_%d.json'%cid))
    items=[x for x in st['interesting']]
    seen={x['address'].lower() for x in items}
    for e in extra:
        if e.lower() not in seen: items.append({'address':e,'codesize':None,'why':['extra']}); seen.add(e.lower())
    single=[x for x in items if not x.get('codesize')]   # precompile-like / no code: isolate
    coded=[x for x in items if x.get('codesize')]
    groups=[[x] for x in single]+[coded[i:i+6] for i in range(0,len(coded),6)]
    rows=[]; errs=[]
    for gi,grp in enumerate(groups):
        ts=[x['address'] for x in grp]
        ds,err=probe(cid,ts,'probe')
        if ds is None:
            if len(ts)>1:
                ds=[];
                for x in ts:
                    d1,e1=probe(cid,[x],'probe-single')
                    if d1 is None: errs.append({'address':x,'error':str(e1)[:300]}); ds.append(None)
                    else: ds.append(d1[0])
            else: errs.append({'address':ts[0],'error':str(err)[:300]}); ds=[None]
        for x,d in zip(grp,ds):
            if d is None: continue
            c=classify(d)
            rows.append({'address':x['address'],'why_listed':x['why'],'stageA':x,'obs':d,'class':c})
    # rerun individually any target that raised a flag inside a batch (isolation)
    for row in rows:
        if row['class']['flags'] and any(len(g)>1 and row['address'] in [y['address'] for y in g] for g in groups):
            d1,e1=probe(cid,[row['address']],'probe-isolated')
            if d1: row['obs_isolated']=d1[0]; row['class_isolated']=classify(d1[0])
    json.dump({'chainId':cid,'name':NET[cid]['name'],'rows':rows,'errors':errs},open(W+'/results/stageB_%d.json'%cid,'w'))
    fl=[(r['address'],r['class']['flags']) for r in rows if r['class']['flags']]
    bal=[r['address'] for r in rows if r['class']['balanceOf_PM'] is not None]
    print(cid,NET[cid]['name'],'targets',len(items),'probed',len(rows),'errors',len(errs),'balanceOf_works',len(bal),'flagged',len(fl),flush=True)
    for f in fl: print('   FLAG',f,flush=True)
if __name__=='__main__':
    extra={}
    import os
    for c in [int(x) for x in sys.argv[1:]]:
        f=W+'/results/extras_%d.json'%c
        run(c,json.load(open(f)) if os.path.exists(f) else ())
