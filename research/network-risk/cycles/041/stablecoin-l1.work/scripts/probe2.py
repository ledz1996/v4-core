import json,sys,time
sys.path.insert(0,'scripts')
from probe import rpc
PM="0x8366a39CC670B4001A1121B8F6A443A643e40951"
O="https://rpc.mainnet.arc.io"
h=int(rpc(O,"eth_blockNumber",[]),16)
b0=rpc(O,"eth_getBlockByNumber",[hex(h-2000),False]); b1=rpc(O,"eth_getBlockByNumber",[hex(h),False])
print("blocktime",(int(b1["timestamp"],16)-int(b0["timestamp"],16))/2000, "head",h, b1["hash"], b1["stateRoot"])
print("header keys",sorted(b1.keys()))
lg=rpc(O,"eth_getLogs",[{"address":PM,"fromBlock":hex(h-2000),"toBlock":hex(h)}],40)
print("pm logs in 2000 blocks", len(lg) if isinstance(lg,list) else lg)
if isinstance(lg,list):
    from collections import Counter
    print(Counter(l["topics"][0][:10] for l in lg)); print("blocks with PM logs",len({l["blockNumber"] for l in lg}), "txs",len({l["transactionHash"] for l in lg}))
    print("pools",Counter(l["topics"][1] for l in lg).most_common(12))
    tx=lg[-1]["transactionHash"]
    for m in ("tenderly_traceTransaction","debug_traceTransaction"):
        r=rpc("https://arc.gateway.tenderly.co",m,[tx] if m[0]=='t' else [tx,{"tracer":"callTracer"}],40)
        print(m,str(r)[:600])
for u in ("https://arc.drpc.org","https://arc-rpc.publicnode.com"):
    for n in (1,50,300,1000):
        t=time.time(); p=rpc(u,"eth_getProof",[PM,[hex(i) for i in range(n)],"latest"],60)
        print(u,n,round(time.time()-t,2), (len(p.get("storageProof",[])) if isinstance(p,dict) and "storageProof" in p else p))
