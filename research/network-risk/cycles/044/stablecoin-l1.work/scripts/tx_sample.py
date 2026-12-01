#!/usr/bin/env python3
# Arc 5042: for a run of blocks, rebuild header hash and receipts root, then list what senders paid per gas.
# usage: tx_sample.py URL FIRST LAST OUT.json
import sys, json, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpt import *
url=sys.argv[1]; a=int(sys.argv[2]); b=int(sys.argv[3]); rpc=mkrpc(url)
FACE="0x3600000000000000000000000000000000000000"
types={}; below=0; ntx=0; minprice=None; mintip=None; face=[]; okh=okr=0; zero_price=0; rows=[]; minover=None
for n in range(a,b+1):
    time.sleep(0.25); blk=rpc("eth_getBlockByNumber",[hex(n),True])["result"]; time.sleep(0.25); rs=rpc("eth_getBlockReceipts",[hex(n)])["result"]
    bf=int(blk["baseFeePerGas"],16)
    okh+=header_hash(blk)==blk["hash"]; okr+=receipts_root(rs)==blk["receiptsRoot"]
    prev=0
    for t,r in zip(blk["transactions"],rs):
        assert t["hash"]==r["transactionHash"]
        ty=int(t["type"],16); types[ty]=types.get(ty,0)+1; ntx+=1
        if ty in (0,1): price=int(t["gasPrice"],16)
        else: price=min(int(t["maxFeePerGas"],16), bf+int(t["maxPriorityFeePerGas"],16))
        eff=int(r["effectiveGasPrice"],16); gu=int(r["cumulativeGasUsed"],16)-prev; prev=int(r["cumulativeGasUsed"],16)
        assert gu==int(r["gasUsed"],16)
        if price<bf or eff<bf: below+=1
        if price==0: zero_price+=1
        if eff!=price: rows.append((n,t["hash"],"effective price differs from the price rebuilt from the transaction fields",eff,price))
        minprice=price if minprice is None else min(minprice,price); mintip=price-bf if mintip is None else min(mintip,price-bf)
        minover=gu if minover is None else min(minover,gu)
        if t["to"] and t["to"].lower()==FACE and t["input"].startswith("0xa9059cbb"):
            face.append({"block":n,"hash":t["hash"],"gasUsed":gu,"status":r["status"],"inputLen":(len(t["input"])-2)//2,"amount":int(t["input"][74:138],16),"price":price})
print("blocks",a,"to",b,"header hash ok",okh,"receipts root ok",okr,"of",b-a+1)
print("transactions",ntx,"types",types,"paying less than the base fee per gas",below,"with price 0",zero_price)
print("lowest price per gas",minprice,"lowest tip per gas",mintip,"lowest gas used by one transaction",minover)
print("direct face transfers (to 0x3600, selector a9059cbb):",len(face))
ok=[f for f in face if f["status"]=="0x1"]
if ok: print("  gas used by successful ones: min",min(f["gasUsed"] for f in ok),"max",max(f["gasUsed"] for f in ok)); print("  ",sorted(ok,key=lambda f:f["gasUsed"])[:3])
print("notes",rows[:5])
json.dump({"url":url,"first":a,"last":b,"headerOk":okh,"receiptsOk":okr,"ntx":ntx,"types":types,"below":below,"zeroPrice":zero_price,"minPrice":minprice,"minTip":mintip,"minGasUsed":minover,"face":face,"notes":rows},open(sys.argv[4],"w"))
