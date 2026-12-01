#!/usr/bin/env python3
# Capture two proven native balances of the Arc PoolManager a few blocks apart, then rebuild the
# receipts of the blocks between them and compare the balance change with the Transfer logs.
import sys, json, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpt import *
url=sys.argv[1]; out=sys.argv[2]; gap=int(sys.argv[3]) if len(sys.argv)>3 else 6
rpc=mkrpc(url)
PM="0x8366a39CC670B4001A1121B8F6A443A643e40951"; F="0x3600000000000000000000000000000000000000"; SYS="0xfffffffffffffffffffffffffffffffffffffffe"
T="0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"; pad="0x"+"0"*24+PM[2:].lower()
def snap():
    for _ in range(40):
        bn=rpc("eth_blockNumber",[])["result"]; p=rpc("eth_getProof",[PM,[],bn])
        if "result" in p:
            h=rpc("eth_getBlockByNumber",[bn,False])["result"]
            assert header_hash(h)==h["hash"]
            acc,_=rlp_dec(walk(hb(h["stateRoot"]),hb(PM),p["result"]["accountProof"]))
            fb=rpc("eth_call",[{"to":F,"data":"0x70a08231"+"0"*24+PM[2:]},bn])["result"]
            return {"block":int(bn,16),"header":h,"proof":p["result"],"provenBalance":int.from_bytes(acc[1],'big'),"faceBalanceOf":int(fb,16)}
    raise SystemExit("no proof inside the window after 40 tries")
a=snap(); print("a",a["block"],a["provenBalance"],a["faceBalanceOf"])
while True:
    b=snap()
    if b["block"]>=a["block"]+gap: break
    time.sleep(0.4)
print("b",b["block"],b["provenBalance"],b["faceBalanceOf"])
nat_in=nat_out=face_in=face_out=0; blocks=[]; faceTx=[]
for n in range(a["block"]+1,b["block"]+1):
    h=rpc("eth_getBlockByNumber",[hex(n),False])["result"]; rs=rpc("eth_getBlockReceipts",[hex(n)])["result"]
    okh=header_hash(h)==h["hash"]; okr=receipts_root(rs)==h["receiptsRoot"]
    blocks.append({"header":h,"receipts":rs,"headerHashOk":okh,"receiptsRootOk":okr})
    for r in rs:
        for l in r["logs"]:
            if l["topics"] and l["topics"][0]==T and len(l["topics"])==3:
                v=int(l["data"],16); ad=l["address"].lower()
                if ad==SYS:
                    if l["topics"][2]==pad: nat_in+=v
                    if l["topics"][1]==pad: nat_out+=v
                if ad==F:
                    if l["topics"][2]==pad: face_in+=v; faceTx.append((n,r["transactionHash"],"in",v,r["status"]))
                    if l["topics"][1]==pad: face_out+=v; faceTx.append((n,r["transactionHash"],"out",v,r["status"]))
    print(" block",n,"txs",len(rs),"header hash ok",okh,"receipts root ok",okr)
chain=all(blocks[i]["header"]["parentHash"]==(a["header"]["hash"] if i==0 else blocks[i-1]["header"]["hash"]) for i in range(len(blocks))) and blocks[-1]["header"]["hash"]==b["header"]["hash"]
d=b["provenBalance"]-a["provenBalance"]
print("parent hashes link a to b:",chain)
print("proven native balance change",d)
print("native Transfer logs (emitter 0xff..fe) in",nat_in,"out",nat_out,"net",nat_in-nat_out,"equal to change:",nat_in-nat_out==d)
print("face Transfer logs (emitter 0x3600) in",face_in,"out",face_out,"net x 1e12",(face_in-face_out)*10**12)
for t in faceTx: print("  ",t)
json.dump({"url":url,"a":a,"b":b,"blocks":blocks,"sum":{"nativeIn":nat_in,"nativeOut":nat_out,"faceIn":face_in,"faceOut":face_out,"provenChange":d,"linked":chain}},open(out,"w"))
