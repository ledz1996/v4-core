# Stage A: enumerate. Scanner (state-override code at the PoolManager address) over address ranges per network.
import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/047/precompile-sweep/harness')
from lib import *
OPS=[1,10,8453,130,7777777,480,57073,1868,42220,196]
def rng(prefix_hex,lo,hi,total=40):
    base=int(prefix_hex,16)<<( (total-len(prefix_hex))*4 ) if False else None
def pref(p20):  # p20: 40-hex-digit address string with trailing zeros -> base int
    return int(p20,16)
def block(base,lo,hi): return [addr(base+i) for i in range(lo,hi+1)]
def ranges(cid):
    r=block(0,0,0x20ff)
    if cid in OPS or cid in (42220,196): r+=block(pref('4200000000000000000000000000000000000000'),0,0xff)
    if cid in (10,7777777): r+=[ '0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000']
    if cid==43114:
        for p in ('0100000000000000000000000000000000000000','0200000000000000000000000000000000000000','0300000000000000000000000000000000000000'): r+=block(pref(p),0,0xff)
    if cid==4326: r+=block(pref('6342000000000000000000000000000000000000'),0,0xff)
    if cid==999:
        r+=block(pref('2000000000000000000000000000000000000000'),0,0xff)+[ '0x2222222222222222222222222222222222222222','0x3333333333333333333333333333333333333333','0x5555555555555555555555555555555555555555']
    if cid==4217:
        r+=block(pref('20c0000000000000000000000000000000000000'),0,0xff)
        r+=['0xfeec000000000000000000000000000000000000','0x403C000000000000000000000000000000000000','0x20FC000000000000000000000000000000000000','0xdec0000000000000000000000000000000000000','0x4E4F4E4345000000000000000000000000000000','0xCCCCCCCC00000000000000000000000000000000','0xAAAAAAAA00000000000000000000000000000000','0xFDC0000000000000000000000000000000000000','0x5165000000000000000000000000000000000000','0xB10C000000000000000000000000000000000000','0xC077000000000000000000000000000000000000','0x1060000000000000000000000000000000000000']
    if cid==5042:
        r+=block(pref('1800000000000000000000000000000000000000'),0,0xff)+block(pref('3600000000000000000000000000000000000000'),0,0xff)
    if cid==42220: r+=['0x471EcE3750Da237f93B8E339c536989b8978a438','0x000000000000000000000000000000000000ce10']
    wn={1:'0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2',42161:'0x82aF49447D8a07e3bd95BD0d56f35241523fBab1',137:'0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270',56:'0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c',43114:'0xB31f66AA3C1e785363F0875A1B74E27b85FD66c7',143:'0x3bd359C1119dA7Da1D913D1C4D2B7c461115433A',196:'0xe538905cf8410324e03A5A23C1c177a474D59b2b'}
    if cid in wn: r.append(wn[cid])
    # dedupe keep order
    seen=set(); out=[]
    for x in r:
        k=x.lower()
        if k not in seen: seen.add(k); out.append(x)
    return out
def run(cid):
    pm=NET[cid]['poolManager']; T=ranges(cid); rows=[]; errs=[]
    B=128
    for i in range(0,len(T),B):
        chunk=T[i:i+B]
        r=ecall(cid,pm,enc_scan(chunk,30000),SCANNER,tag='scan',value=0)
        if 'result' not in r:
            # retry smaller
            sub=[]
            for j in range(0,len(chunk),16):
                r2=ecall(cid,pm,enc_scan(chunk[j:j+16],30000),SCANNER,tag='scan16')
                if 'result' in r2: sub+=dec_arr2(r2['result'])
                else: errs.append(str(r2)[:200]); 
            rows+=sub
            if errs and len(errs)>3: break
        else: rows+=dec_arr2(r['result'])
    used=[x[6] for x in rows]
    from collections import Counter
    base=Counter(used).most_common(1)[0][0] if used else None
    interesting=[]
    for x in rows:
        a_='0x'+hex(x[0])[2:].rjust(40,'0')
        why=[]
        if x[1]>0: why.append('code')
        if base is not None and x[6]<base*0.5: why.append('warm (EXTCODESIZE gas %d vs cold baseline %d)'%(x[6],base))
        if x[3] and x[4]>0: why.append('answers empty staticcall')
        if why: interesting.append({'address':a_,'codesize':x[1],'codehash':hex(x[2]),'empty_staticcall_ok':x[3],'rds':x[4],'gas_call':x[5],'gas_extcodesize':x[6],'why':why})
    res={'chainId':cid,'name':NET[cid]['name'],'scanned':len(rows),'requested':len(T),'baseline_gas_cold_empty':base,'errors':errs[:5],'interesting':interesting}
    json.dump(res,open(W+'/results/stageA_%d.json'%cid,'w'),indent=0)
    print(cid,NET[cid]['name'],'scanned',len(rows),'/',len(T),'baseline',base,'interesting',len(interesting),'errs',len(errs),flush=True)
if __name__=='__main__':
    for c in [int(x) for x in sys.argv[1:]]: run(c)
