#!/usr/bin/env python3
# Face Transfer logs that name the PoolManager as recipient or sender in a recent block range.
import sys, json, urllib.request
url=sys.argv[1]; span=int(sys.argv[2])
PM="0x8366a39cc670b4001a1121b8f6a443a643e40951"; F="0x3600000000000000000000000000000000000000"
T="0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"; pad="0x"+"0"*24+PM[2:]
def rpc(m,p):
    req = urllib.request.Request(url, data=json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode(), headers={"content-type":"application/json","user-agent":"curl/8"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())
bn=int(rpc("eth_blockNumber",[])["result"],16)
out={"head":bn,"in":[], "out":[]}
for name,topics in (("in",[T,None,pad]),("out",[T,pad])):
    r=rpc("eth_getLogs",[{"address":F,"fromBlock":hex(bn-span),"toBlock":hex(bn),"topics":topics}])
    if "result" not in r: print(name,"error",r); continue
    out[name]=r["result"]; print(name,len(r["result"]))
    for l in r["result"][-6:]: print("  ",int(l["blockNumber"],16),l["transactionHash"],"from",l["topics"][1][26:],"to",l["topics"][2][26:],int(l["data"],16))
json.dump(out,open(sys.argv[3],"w"))
