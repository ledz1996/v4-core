import json, sys, urllib.request, hashlib
def rpc(u,m,p):
    r=urllib.request.Request(u,json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode(),{"content-type":"application/json","user-agent":"curl/8"})
    return json.load(urllib.request.urlopen(r,timeout=30))
PM="0x33620f62c5b9b2086dd6b62f4a297a9f30347029"
out={}
for u in ["https://tempo-rpc.publicnode.com","https://rpc.mainnet.tempo.xyz"]:
    o={"clientVersion":rpc(u,"web3_clientVersion",[])["result"]}
    blk=rpc(u,"eth_getBlockByNumber",["latest",False])["result"]; o["block"]=[int(blk["number"],16),blk["hash"],int(blk["timestamp"],16)]
    code=bytes.fromhex(rpc(u,"eth_getCode",[PM,blk["number"]])["result"][2:])
    o["codeLen"]=len(code); o["codeSha256"]=hashlib.sha256(code).hexdigest()
    # linear sweep; stop at first INVALID 0xfe followed by metadata is not assumed: sweep whole code
    i=0; ef=[]; 
    while i<len(code):
        op=code[i]
        if op==0xef: ef.append(i)
        i+= 1+(op-0x5f if 0x60<=op<=0x7f else 0)
    o["efAtInstructionBoundary"]=ef
    o["efBytesAnywhere"]=code.count(b"\xef")
    target="0x00000000000000000000000000000000000ef0ef"
    for code_ in ["0xef","0x60ef"]:
        r=rpc(u,"eth_call",[{"to":target,"data":"0x","gas":"0x100000"},"latest",{target:{"code":code_}}])
        o["call_code_"+code_]=r.get("result",r.get("error"))
    out[u]=o
print(json.dumps(out,indent=1))
