#!/usr/bin/env python3
# Arc 5042: gas used by mined transactions that call transfer on the face 0x3600...00 directly.
import sys, json, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpt import *
rpc=mkrpc("https://rpc.mainnet.arc.io"); FACE="0x3600000000000000000000000000000000000000"; T="0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
head=int(rpc("eth_blockNumber",[])["result"],16); seen=set(); face=[]; looked=0
for w in range(8):
    hi=head-2-400*w; time.sleep(0.3)
    logs=rpc("eth_getLogs",[{"address":FACE,"topics":[T],"fromBlock":hex(hi-399),"toBlock":hex(hi)}]).get("result") or []
    for l in logs:
        h=l["transactionHash"]
        if h in seen: continue
        seen.add(h)
        if int(l["transactionIndex"],16)>40 or looked>=220: continue
        looked+=1; time.sleep(0.2); t=rpc("eth_getTransactionByHash",[h])["result"]
        if t and t["to"] and t["to"].lower()==FACE and t["input"].startswith("0xa9059cbb"):
            time.sleep(0.2); r=rpc("eth_getTransactionReceipt",[h])["result"]
            face.append({"hash":h,"block":int(t["blockNumber"],16),"gasUsed":int(r["gasUsed"],16),"status":r["status"],"amount":int(t["input"][74:138],16),"to":"0x"+t["input"][34:74],"type":t["type"],"logs":len(r["logs"]),"inputBytes":(len(t["input"])-2)//2,"zeroBytes":sum(1 for i in range(2,len(t["input"]),2) if t["input"][i:i+2]=="00"),"price":int(r["effectiveGasPrice"],16)})
ok=[f for f in face if f["status"]=="0x1"]
print("transactions looked at",looked,"direct face transfers",len(face),"successful",len(ok))
if ok:
    gs=sorted(f["gasUsed"] for f in ok); print("gas used: min",gs[0],"median",gs[len(gs)//2],"max",gs[-1]); print("distinct values",sorted(set(gs))[:12])
    lo=min(ok,key=lambda f:f["gasUsed"]); print("lowest",lo)
    # rebuild the receipts root of the block of the lowest one
    n=lo["block"]; blk=rpc("eth_getBlockByNumber",[hex(n),False])["result"]; time.sleep(0.3); rs=rpc("eth_getBlockReceipts",[hex(n)])["result"]
    i=[r["transactionHash"] for r in rs].index(lo["hash"]); gu=int(rs[i]["cumulativeGasUsed"],16)-(int(rs[i-1]["cumulativeGasUsed"],16) if i else 0)
    lo["receiptsRootOk"]=receipts_root(rs)==blk["receiptsRoot"]; lo["headerOk"]=header_hash(blk)==blk["hash"]; lo["gasFromCumulative"]=gu; lo["blockHash"]=blk["hash"]; lo["baseFee"]=int(blk["baseFeePerGas"],16)
    intrinsic=21000+16*(lo["inputBytes"]-lo["zeroBytes"])+4*lo["zeroBytes"]
    lo["intrinsic"]=intrinsic; lo["executionGas"]=gu-intrinsic
    print("lowest after receipts root check",lo)
    print("price per gas paid by these senders: min",min(f["price"] for f in ok))
json.dump({"looked":looked,"face":face},open(sys.argv[1],"w"))
