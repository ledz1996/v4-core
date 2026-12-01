import json, urllib.request
def rpc(u,m,p):
    r=urllib.request.Request(u,json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode(),{"content-type":"application/json","user-agent":"curl/8"})
    try: return json.load(urllib.request.urlopen(r,timeout=30))
    except urllib.error.HTTPError as e: return {"http":e.code,"body":e.read()[:200].decode(errors="replace")}
PM="0x8366a39CC670B4001A1121B8F6A443A643e40951"; out={}
for u in ["https://rpc.mainnet.arc.io","https://arc-rpc.publicnode.com","https://arc.drpc.org","https://arc.gateway.tenderly.co"]:
    o={}
    o["clientVersion"]=rpc(u,"web3_clientVersion",[]).get("result")
    o["arc_getVersion"]=str(rpc(u,"arc_getVersion",[]))[:200]
    head=rpc(u,"eth_blockNumber",[]).get("result")
    if head:
        h=int(head,16); o["head"]=h
        for back in (0,1,5,100):
            r=rpc(u,"eth_getProof",[PM,["0x0"],hex(h-back)])
            o["proof_back_%d"%back]= "ok" if "result" in r else str(r.get("error",r))[:160]
    out[u]=o
print(json.dumps(out,indent=1))
