#!/usr/bin/env python3
# Arc 5042: one batch at the head. Proven native balance of the PoolManager against the face's balanceOf, and the face proxy account.
import sys, json, os, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpt import *
P=sys.argv[1]; PM="0x8366a39CC670B4001A1121B8F6A443A643e40951"; F="0x3600000000000000000000000000000000000000"
IMPL="0x7050c9e0f4ca769c69bd3a8ef740bc37934f8e2c036e5a723fd8ee048ed3f8c3"
calls=[("eth_getBlockByNumber",["latest",False]),("eth_getProof",[PM,[],"latest"]),("eth_getProof",[F,[IMPL],"latest"]),("eth_call",[{"to":F,"data":"0x70a08231"+"0"*24+PM[2:]},"latest"]),("eth_call",[{"to":F,"data":"0x313ce567"},"latest"])]
for attempt in range(6):
    try:
        req=urllib.request.Request(P,data=json.dumps([{"jsonrpc":"2.0","id":i,"method":m,"params":p} for i,(m,p) in enumerate(calls)]).encode(),headers={"content-type":"application/json","user-agent":"curl/8"})
        r=sorted(json.loads(urllib.request.urlopen(req,timeout=60).read()),key=lambda x:x["id"]); h=r[0]["result"]; assert header_hash(h)==h["hash"]
        acc,_=rlp_dec(walk(hb(h["stateRoot"]),hb(PM),r[1]["result"]["accountProof"])); bal=int.from_bytes(acc[1],'big')
        fa,_=rlp_dec(walk(hb(h["stateRoot"]),hb(F),r[2]["result"]["accountProof"]))
        sp=r[2]["result"]["storageProof"][0]; v=walk(fa[2],bytes.fromhex(sp["key"][2:].rjust(64,'0')),sp["proof"]); impl=rlp_dec(v)[0].hex() if v else None
        face=int(r[3]["result"],16); dec=int(r[4]["result"],16)
        if face!=bal//10**12: print("face answer and proven balance are of different heads, batch taken again"); time.sleep(0.7); continue
        break
    except Exception as e:
        if "429" in repr(e) or "403" in repr(e): raise SystemExit("refused: "+repr(e)[:100])
        print("retry",repr(e)[:100]); time.sleep(0.7)
else: raise SystemExit("no consistent batch")
o={"endpoint":P,"block":int(h["number"],16),"hash":h["hash"],"stateRoot":h["stateRoot"],"pmProvenBalanceWei":bal,"pmCodeHash":acc[3].hex(),"faceBalanceOf":face,"faceDecimals":dec,"floorDiv":bal//10**12,"remainderWei":bal%10**12,"faceProvenBalance":int.from_bytes(fa[1],'big'),"faceNonce":int.from_bytes(fa[0],'big'),"faceCodeHash":fa[3].hex(),"faceImplSlot":impl,"raw":r}
print({k:v for k,v in o.items() if k!="raw"}); json.dump(o,open(sys.argv[2],"w"))
