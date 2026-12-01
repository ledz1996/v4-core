#!/usr/bin/env python3
# Planted faults: which wrong fee rules would the proven 64 block run notice?
import sys, json, os, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import feemodel as fm
d=json.load(open(sys.argv[1])); rows=d["result"]["rows"]; fp=d["feeParams"]
def run(fp, cfg=fm.MAINNET, nofp=False):
    bs=bn=0
    for i in range(1,len(rows)):
        r=rows[i]; ps=rows[i-1]["ring"]["smoothed"]
        s,nb,raw=fm.next_values(ps,r["gasUsed"],r["gasLimit"],r["baseFee"],None if nofp else fp,cfg)
        bs+=s!=r["ring"]["smoothed"]; bn+=nb!=r["ring"]["nextBaseFee"]
    return bs,bn
print("as read: smoothed mismatches, next base fee mismatches",run(fp))
for name,ch in (("alpha 19",{"alpha":19}),("alpha 21",{"alpha":21}),("minBaseFee 19.999999999 gwei",{"min":19_999_999_999}),("minBaseFee 17241379 wei",{"min":17_241_379}),("minBaseFee 0",{"min":0}),("maxBaseFee 0, clamp skipped",{"max":0}),("kRate 100",{"kRate":100}),("inverse elasticity 7500",{"iem":7500})):
    f=dict(fp); f.update(ch); print(name,"->",run(f))
print("ProtocolConfig unavailable (no clamp, defaults) ->",run(fp,nofp=True))
c=dict(fm.MAINNET); c["absmin"]=20_000_000_001; print("absolute floor 20 gwei + 1 ->",run(fp,c))
