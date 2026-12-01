import json,sys,urllib.request,ssl,time
ctx=ssl.create_default_context()
def rpc(u,m,p,t=20):
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode()
    req=urllib.request.Request(u,body,{"content-type":"application/json","user-agent":"curl/8"})
    try:
        with urllib.request.urlopen(req,timeout=t,context=ctx) as r: d=json.load(r)
    except Exception as e: return {"exc":str(e)[:150]}
    return d.get("result") if "error" not in d else {"error":str(d["error"])[:200]}
PM={5042:"0x8366a39CC670B4001A1121B8F6A443A643e40951",4217:"0x33620f62c5b9b2086dd6b62f4a297a9f30347029"}
EP={5042:["https://rpc.mainnet.arc.io","https://arc.drpc.org","https://arc-rpc.publicnode.com","https://arc-mainnet.public.blastapi.io","https://arc.api.pocket.network","https://rpc.arc.network","https://arc.gateway.tenderly.co","https://api.zan.top/arc-mainnet","https://arc.api.onfinality.io/public","https://arc.blockpi.network/v1/rpc/public","https://arc-mainnet.g.alchemy.com/public","https://1rpc.io/arc","https://arc.meowrpc.com","https://rpc.ankr.com/arc","https://arc.lava.build","https://arc.rpc.thirdweb.com","https://5042.rpc.thirdweb.com","https://arc-mainnet.rpc.grove.city/v1/01fdb492","https://arc.therpc.io","https://arc.rpc.subquery.network/public"],
    4217:["https://rpc.mainnet.tempo.xyz","https://tempo.drpc.org","https://tempo-rpc.publicnode.com","https://4217.rpc.thirdweb.com","https://rpc.tempo.xyz","https://tempo.api.pocket.network","https://tempo.gateway.tenderly.co","https://tempo-mainnet.public.blastapi.io","https://tempo.api.onfinality.io/public","https://1rpc.io/tempo","https://tempo.lava.build"]}
out={}
for cid in (int(x) for x in sys.argv[1:]):
    for u in EP[cid]:
        ci=rpc(u,"eth_chainId",[])
        if not isinstance(ci,str): print(cid,u,"DOWN",ci); continue
        r={"chainId":ci,"client":rpc(u,"web3_clientVersion",[]),"head":rpc(u,"eth_blockNumber",[])}
        if cid==5042: r["arc_getVersion"]=rpc(u,"arc_getVersion",[])
        h=int(r["head"],16) if isinstance(r["head"],str) else 0
        for tag,n in (("latest","latest"),("head-1",hex(h-1)),("head-20",hex(h-20)),("head-1000",hex(h-1000)),("head-100000",hex(h-100000))):
            p=rpc(u,"eth_getProof",[PM[cid],["0x0"],n])
            r["proof_"+tag]= (len(p.get("accountProof",[])),p.get("storageHash")) if isinstance(p,dict) and "accountProof" in p else p
        r["traceBlock"]=str(rpc(u,"debug_traceBlockByNumber",[hex(h-2),{"tracer":"prestateTracer"}]))[:120]
        r["traceCall"]=str(rpc(u,"debug_traceCall",[{"to":PM[cid],"data":"0x8da5cb5b"},"latest",{"tracer":"callTracer"}]))[:120]
        r["simulateV1"]=str(rpc(u,"eth_simulateV1",[{"blockStateCalls":[{"calls":[{"to":PM[cid],"data":"0x8da5cb5b"}]}]},"latest"]))[:120]
        r["finalized"]=(rpc(u,"eth_getBlockByNumber",["finalized",False]) or {}).get("number") if True else None
        r["storageAt_old"]=str(rpc(u,"eth_getStorageAt",[PM[cid],"0x0",hex(h-100000)]))[:80]
        r["pending"]=str(rpc(u,"eth_getBlockByNumber",["pending",False]))[:100]
        r["txpool"]=str(rpc(u,"txpool_status",[]))[:100]
        r["pendingFilter"]=str(rpc(u,"eth_newPendingTransactionFilter",[]))[:100]
        r["blockReceipts"]=str(rpc(u,"eth_getBlockReceipts",[hex(h-2)]))[:60]
        r["t"]=time.time()
        out[u]=r; print(cid,u,json.dumps(r,indent=0)); sys.stdout.flush()
json.dump(out,open("out/probe_%s.json"%"_".join(sys.argv[1:]),"w"),indent=1)
