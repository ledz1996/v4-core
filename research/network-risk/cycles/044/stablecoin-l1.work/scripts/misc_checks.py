#!/usr/bin/env python3
# Arc 5042: genesis hash on three endpoints, direct face transfers with their gas, role accounts by proof, a base fee sample over history.
import sys, json, os, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpt import *
out={}
EPS=["https://rpc.mainnet.arc.io","https://arc-rpc.publicnode.com","https://arc.drpc.org"]
GEN="0x09944e07412986bb417fd0006c89ffb71ee523d68ce2017ec2dabc944c42edad"
out["genesis"]={}
for u in EPS:
    try:
        g=mkrpc(u)("eth_getBlockByNumber",["0x0",False]).get("result")
        out["genesis"][u]={"hash":g["hash"] if g else None,"equalsSourceConstant":bool(g) and g["hash"]==GEN,"rebuilt":bool(g) and header_hash(g)==g["hash"],"baseFee":g and g.get("baseFeePerGas"),"extraData":g and g.get("extraData")}
    except Exception as e: out["genesis"][u]={"error":repr(e)[:100]}
    time.sleep(0.4)
print("genesis",json.dumps(out["genesis"],indent=1))
rpc=mkrpc(EPS[0]); head=int(rpc("eth_blockNumber",[])["result"],16)
# direct face transfers
FACE="0x3600000000000000000000000000000000000000"; T="0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
lg=rpc("eth_getLogs",[{"address":FACE,"topics":[T],"fromBlock":hex(head-400),"toBlock":hex(head-2)}])
logs=lg.get("result") or []; print("face Transfer logs in the last 400 blocks",len(logs), lg.get("error"))
seen={}; face=[]
for l in logs:
    h=l["transactionHash"]
    if h in seen: continue
    seen[h]=1
    if len(face)>=6 or len(seen)>60: break
    time.sleep(0.25); t=rpc("eth_getTransactionByHash",[h])["result"]
    if t["to"] and t["to"].lower()==FACE and t["input"].startswith("0xa9059cbb"):
        n=int(t["blockNumber"],16); time.sleep(0.25); blk=rpc("eth_getBlockByNumber",[hex(n),False])["result"]; time.sleep(0.25); rs=rpc("eth_getBlockReceipts",[hex(n)])["result"]
        i=int(t["transactionIndex"],16); gu=int(rs[i]["cumulativeGasUsed"],16)-(int(rs[i-1]["cumulativeGasUsed"],16) if i else 0)
        to="0x"+t["input"][34:74]; time.sleep(0.25); code=rpc("eth_getCode",[to,hex(n)])["result"]
        face.append({"hash":h,"block":n,"gasUsed":gu,"status":rs[i]["status"],"receiptsRootOk":receipts_root(rs)==blk["receiptsRoot"],"headerOk":header_hash(blk)==blk["hash"],"amount":int(t["input"][74:138],16),"type":t["type"],"logs":len(rs[i]["logs"]),"recipientCodeLen":(len(code)-2)//2,"inputBytes":(len(t["input"])-2)//2,"accessList":len(t.get("accessList") or [])})
out["faceTransfers"]=face
for f in face: print("  face transfer",f)
# role accounts by proof at the head, one batch
P="https://arc-rpc.publicnode.com"
roles={"controller":"0x41fe044f1f71ff69f46f35f41ec93369a0e94733","owner":"0xa5fed552f38e11291dd2fc9cb91e2a5f6ae86ed4","proxyAdmin":"0xbd3738ab866eff9b0908ef8985d00eeca22da4ef","pauserSlotValue":"0x85c8825829fc649694d569bccc374e8382df2d12","implementation":"0x695d85e3437daa1f8f6de97c5aedf75b82dea80a"}
EMPTY="c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
for attempt in range(10):
    try:
        calls=[("eth_getBlockByNumber",["latest",False])]+[("eth_getProof",[a,[],"latest"]) for a in roles.values()]
        req=urllib.request.Request(P,data=json.dumps([{"jsonrpc":"2.0","id":i,"method":m,"params":p} for i,(m,p) in enumerate(calls)]).encode(),headers={"content-type":"application/json","user-agent":"curl/8"})
        r=sorted(json.loads(urllib.request.urlopen(req,timeout=60).read()),key=lambda x:x["id"]); h=r[0]["result"]; assert header_hash(h)==h["hash"]
        ro={}
        for (name,a),x in zip(roles.items(),r[1:]):
            leaf=walk(hb(h["stateRoot"]),hb(a),x["result"]["accountProof"])
            if leaf is None: ro[name]={"address":a,"absent":True}; continue
            acc,_=rlp_dec(leaf); ro[name]={"address":a,"nonce":int.from_bytes(acc[0],'big'),"balance":int.from_bytes(acc[1],'big'),"codeHash":acc[3].hex(),"hasCode":acc[3].hex()!=EMPTY}
        out["roles"]={"block":int(h["number"],16),"hash":h["hash"],"accounts":ro}; break
    except Exception as e: print("retry roles",repr(e)[:100]); time.sleep(0.6)
print("roles",json.dumps(out.get("roles"),indent=1))
# FeeParamsUpdated logs of ProtocolConfig over the whole chain, if the endpoint allows the range
PC="0x3600000000000000000000000000000000000001"
for u in EPS[:2]:
    try:
        time.sleep(0.4); lg=mkrpc(u)("eth_getLogs",[{"address":PC,"fromBlock":"0x0","toBlock":hex(head)}])
        out.setdefault("pcLogs",{})[u]={"count":len(lg["result"]) if "result" in lg else None,"error":lg.get("error"),"logs":lg.get("result")}
        print("ProtocolConfig logs since genesis on",u,":",len(lg["result"]) if "result" in lg else lg.get("error"))
        for l in (lg.get("result") or [])[:20]: print("   block",int(l["blockNumber"],16),"topic0",l["topics"][0],"data",l["data"][:200])
    except Exception as e: print("pc logs",u,repr(e)[:120])
# base fee sample over history
sample=[]; K=120
for i in range(K+1):
    n=max(1,head*i//K); time.sleep(0.2)
    try:
        x=rpc("eth_getBlockByNumber",[hex(n),False])["result"]
        sample.append({"n":n,"baseFee":int(x["baseFeePerGas"],16),"hashOk":header_hash(x)==x["hash"],"gasUsed":int(x["gasUsed"],16),"extra":x["extraData"],"timestamp":int(x["timestamp"],16)})
    except Exception as e: sample.append({"n":n,"error":repr(e)[:80]})
good=[s for s in sample if "baseFee" in s]
out["historySample"]=sample
print("history sample",len(good),"headers of",K+1,"hash ok",sum(s["hashOk"] for s in good),"base fee min",min(s["baseFee"] for s in good),"max",max(s["baseFee"] for s in good),"below 20 gwei",sum(s["baseFee"]<20_000_000_000 for s in good),"above 20 gwei",sum(s["baseFee"]>20_000_000_000 for s in good))
print("first",good[0],"last",good[-1])
json.dump(out,open(sys.argv[1],"w"))
