#!/usr/bin/env python3
# eth_call against a probe placed by state override. usage: ovr.py URL FACE TARGET LABEL
import sys, json, urllib.request, subprocess
url, face, target, label = sys.argv[1:5]
P = "0x00000000000000000000000000000000000c0de1"
code = open(__file__.rsplit('/',2)[0]+"/probe/probe.hex").read().strip()
def rpc(m,p):
    req = urllib.request.Request(url, data=json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode(), headers={"content-type":"application/json","user-agent":"curl/8"})
    return json.loads(urllib.request.urlopen(req, timeout=40).read())
def enc(sig,*a): return subprocess.check_output(["cast","calldata",sig,*map(str,a)]).decode().strip()
def dec(sig,data): return subprocess.check_output(["cast","abi-decode",sig,data]).decode().strip().split("\n")
ovr = {P: {"code": code, "balance": hex(10*10**18)}}
bn = rpc("eth_blockNumber",[])["result"]
res = {"url":url,"block":bn,"probe":P,"face":face,"target":target,"calls":{}}
def call(name, sig, args, outsig, frm="0x00000000000000000000000000000000000c0de2"):
    data = enc(sig,*args)
    r = rpc("eth_call",[{"from":frm,"to":P,"data":data},bn,ovr])
    res["calls"][name] = {"data":data,"raw":r}
    if "result" in r:
        try: print(name, dec(outsig, r["result"]))
        except Exception as e: print(name, "undecodable", r["result"][:200])
    else: print(name, "ERROR", r.get("error"))
V="viaFace(address,address,uint256,uint256)(uint256,uint256,bool,bytes,uint256,uint256,uint256,uint256)"
call("face transfer of 1 face unit, no value", V, [face,target,1,0], V)
call("face transfer of 1000000 face units, no value", V, [face,target,10**6,0], V)
call("face transfer of 1 face unit with 1 wei value", V, [face,target,1,1], V)
call("face transfer of 0 with no value", V, [face,target,0,0], V)
Pn="plain(address,uint256)(uint256,bool,bytes,uint256)"
call("plain value call of 1e18", Pn, [target,10**18], Pn)
B="boom(address,address,uint256)(uint256,uint256,uint256,uint256)"
call("selfdestruct payout of 1e18", B, [face,target,10**18], B)
# direct call with the target as sender: what a take of the face currency does
t = enc("transfer(address,uint256)", "0x00000000000000000000000000000000000c0de3", 1)
r = rpc("eth_call",[{"from":target,"to":face,"data":t},bn]); res["calls"]["transfer from target as sender"]={"data":t,"raw":r}; print("face.transfer(c0de3,1) with target as msg.sender:", r.get("result", r.get("error")))
json.dump(res, open(f"{__file__.rsplit('/',2)[0]}/raw/ovr_{label}_{bn}.json","w"), indent=1)
