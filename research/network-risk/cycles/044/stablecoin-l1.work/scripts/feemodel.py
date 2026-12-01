# Second implementation, in Python integers, of Arc's next base fee rule as read in arc-node at tag v0.8.6
# (crates/execution-config/src/gas_fee.rs, protocol_config.rs, chainspec.rs, crates/evm/src/executor.rs).
U64=2**64-1
def ema(smoothed, raw, alpha):
    if alpha>100: return None
    v=((100-alpha)*smoothed+alpha*raw)//100
    return v if v<=U64 else None
def calc(gas_used, gas_limit, base_fee, k_rate, iem):
    target=min(gas_limit*iem//10000, U64)
    if target==0 or k_rate==0: return base_fee
    den=target*10000//k_rate
    if den==0: return base_fee
    if gas_used==target: return base_fee
    if gas_used>target:
        inc=min(base_fee*(gas_used-target)//den, U64)
        return min(base_fee+max(1,inc), U64)
    dec=min(base_fee*(target-gas_used)//den, U64)
    return max(base_fee-dec, 0)
def clamp_protocol(fee, mn, mx):
    mx=mx if mx<=U64 else U64; mn=mn if mn<=U64 else U64
    if mx==0 or mx<mn: return fee
    return max(mn, min(fee, mx))
MAINNET=dict(alpha=(1,20,100), k=(1,200,1000), iem=(1,5000,9000), absmin=1, absmax=20_000_000_000_000)
def resolve(b, v): return v if b[0]<=v<=b[2] else b[1]
def next_values(prev_smoothed, gas_used, gas_limit, base_fee, fp, cfg=MAINNET):
    """fp: dict alpha,kRate,iem,min,max or None. Returns (smoothed, nextBaseFee, rawNext)."""
    if fp is None: a,k,i=cfg['alpha'][1],cfg['k'][1],cfg['iem'][1]
    else: a,k,i=resolve(cfg['alpha'],fp['alpha']),resolve(cfg['k'],fp['kRate']),resolve(cfg['iem'],fp['iem'])
    s=ema(prev_smoothed, gas_used, a)
    if s is None: s=gas_used
    raw=calc(s, gas_limit, base_fee, k, i)
    c=raw if fp is None else clamp_protocol(raw, fp['min'], fp['max'])
    return s, max(cfg['absmin'], min(c, cfg['absmax'])), raw
def selftest():
    # vectors copied from the test table in gas_fee.rs at the fetched commit (k_rate 200, inverse elasticity 7500)
    t=[(1000,10000,1000000,982667),(1000,U64,1000000,980001),(3,3,U64,U64),(3,3,451123121293128,455634352506059),
       (100000,300000,U64,18241780250668334375),(0,30000000,0,0),(3,3,0,1),(3,3,1,2),(3,3,7,8),
       (0,30000000,160000000000,156800000000),(1,30000000,160000000000,156800000143),(2,30000000,160000000000,156800000285),
       (3,30000000,160000000000,156800000427),(14999998,30000000,160000000000,158933333049),(14999999,30000000,160000000000,158933333192),
       (15000000,30000000,160000000000,158933333334),(15000001,30000000,160000000000,158933333476),(15000002,30000000,160000000000,158933333618),
       (15000003,30000000,160000000000,158933333760),(30000000,30000000,160000000000,161066666666),(29999999,30000000,160000000000,161066666524),
       (29999998,30000000,160000000000,161066666382),(1,3,160000000000,158400000000),(2,3,160000000000,160000000000),(3,3,160000000000,161600000000),
       (0,30000000,1,1)]
    bad=[x for x in t if calc(x[0],x[1],x[2],200,7500)!=x[3]]
    t2=[(200,7500,0,30000000,1,1),(200,5000,0,30000000,1,1),(9000,0,1,30000000,10000,10000),(10000,10000,0,30000000,1,0),
        (10000,10000,0,30000000,10000,0),(0,1,0,30000000,8888,8888),(200,5000,0,30000000,0,0),(0,0,0,3,1,1),(0,0,1,3,1,1)]
    bad+=[x for x in t2 if calc(x[2],x[3],x[4],x[0],x[1])!=x[5]]
    e=[(100,200,101,None),(123456,987654,0,123456),(111,222,100,222),(100,200,50,150),(1,2,33,1),(1,3,50,2)]
    bad+=[x for x in e if ema(x[0],x[1],x[2])!=x[3]]
    c=[(0,0,1000000,1000000),(2000000,1000000,1500000,1500000),(1000000,10000000,999999,1000000),(1000000,10000000,10000001,10000000),
       (1000000,10000000,4000000,4000000),(1000000,1000000,900000,1000000),(1000000,1000000,2000000,1000000)]
    bad+=[x for x in c if clamp_protocol(x[2],x[0],x[1])!=x[3]]
    return len(t)+len(t2)+len(e)+len(c), bad
if __name__=="__main__":
    n,bad=selftest(); print("source test vectors",n,"mismatches",len(bad),bad)
