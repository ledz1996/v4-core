#!/usr/bin/env python3
# Tempo: prove the native balance field of a sample of accounts from a header whose hash is rebuilt
# with Tempo's header encoding, read BALANCE through a probe with no balance override, try a call
# that carries value, and scan recent blocks for any transaction with a non-zero value.
import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpt import *
url=sys.argv[1]; out=sys.argv[2]; nscan=int(sys.argv[3]); rpc=mkrpc(url)
def inner(h):
    f=[hb(h["parentHash"]),hb(h["sha3Uncles"]),hb(h["miner"]),hb(h["stateRoot"]),hb(h["transactionsRoot"]),hb(h["receiptsRoot"]),hb(h["logsBloom"]),hi(h["difficulty"]),hi(h["number"]),hi(h["gasLimit"]),hi(h["gasUsed"]),hi(h["timestamp"]),hb(h["extraData"]),hb(h["mixHash"]),hb(h["nonce"])]
    for kk,fn in (("baseFeePerGas",hi),("withdrawalsRoot",hb),("blobGasUsed",hi),("excessBlobGas",hi),("parentBeaconBlockRoot",hb),("requestsHash",hb)):
        if kk in h and h[kk] is not None: f.append(fn(h[kk]))
    return f
def num(x): return lb(int(x,16) if isinstance(x,str) else x)
def tempo_hash(h):
    o=[hi(h["mainBlockGeneralGasLimit"]),hi(h["sharedGasLimit"]),hi(h["timestampMillisPart"]),inner(h)]
    cc=h.get("consensusContext")
    if cc: o.append([num(cc["epoch"]),num(cc["view"]),num(cc["parentView"]),hb(cc["proposer"])])
    return "0x"+k(enc(o)).hex()
bn=rpc("eth_blockNumber",[])["result"]; h=rpc("eth_getBlockByNumber",[bn,False])["result"]
res={"url":url,"block":bn,"header":h,"headerHashOk":tempo_hash(h)==h["hash"],"accounts":{}}
print("block",int(bn,16),"hash",h["hash"],"tempo header hash rebuilt:",res["headerHashOk"],"withdrawals",h.get("withdrawals"))
# sample: PoolManager, block proposer address, routers, Permit2, TIP-20 token, fee manager, senders of recent transactions
sample={"PoolManager":"0x33620f62c5b9b2086dd6b62f4a297a9f30347029","miner":h["miner"],"UniversalRouter":"0xa2dc7d0266f0cc50b3eeaf36c9bfcecff1beea91","UniversalRouter2":"0x182a927119D56008d921126764bF884221b10f59","PositionManager":"0x3fc79444f8eacc1894775493ff3fa41f1e35ce11","Permit2":"0x000000000022D473030F116dDEE9F6B43aC78BA3","TIP20 0x20c0..00":"0x20c0000000000000000000000000000000000000","FeeManager":"0xfeec000000000000000000000000000000000000","zero":"0x0000000000000000000000000000000000000000"}
vals=0; txs=0; senders=[]
scan=[]
for n in range(int(bn,16)-nscan+1,int(bn,16)+1):
    b=rpc("eth_getBlockByNumber",[hex(n),True])["result"]
    for t in b["transactions"]:
        txs+=1; v=int(t.get("value","0x0") or "0x0",16)
        cv=sum(int(c.get("value","0x0") or "0x0",16) for c in (t.get("calls") or []))
        if v or cv: vals+=1; scan.append(t["hash"])
        if len(senders)<8 and t["from"] not in senders: senders.append(t["from"])
    if b.get("withdrawals"): scan.append("withdrawals in block %d"%n)
for i,s in enumerate(senders): sample["sender%d"%i]=s
print("scanned",nscan,"blocks,",txs,"transactions, with non-zero value or call value:",vals, scan[:5])
res["scan"]={"blocks":nscan,"transactions":txs,"nonZeroValue":vals,"hits":scan}
root=hb(h["stateRoot"])
for name,a in sample.items():
    p=rpc("eth_getProof",[a,[],bn])
    if "result" not in p: print(name,a,"proof error",p.get("error")); continue
    leaf=walk(root,hb(a),p["result"]["accountProof"])
    bal=None if leaf is None else int.from_bytes(rlp_dec(leaf)[0][1],'big')
    gb=rpc("eth_getBalance",[a,bn])["result"]
    res["accounts"][name]={"address":a,"proof":p["result"],"provenBalance":bal,"absent":leaf is None,"getBalance":gb}
    print(" ",name,a,"account absent from the state trie" if leaf is None else "proven balance field %d"%bal,"| eth_getBalance",int(gb,16))
P="0x00000000000000000000000000000000000c0de1"; code=open(os.path.dirname(os.path.abspath(__file__))+"/../probe/probe.hex").read().strip()
import subprocess
def cd(sig,*a): return subprocess.check_output(["cast","calldata",sig,*map(str,a)]).decode().strip()
PM=sample["PoolManager"]
r=rpc("eth_call",[{"from":senders[0] if senders else P,"to":P,"data":cd("plain(address,uint256)",PM,0)},bn,{P:{"code":code}}]); res["balanceNoOverride"]=r
print("probe with code override only, BALANCE(PoolManager) before and after a zero value call:", r.get("result",r.get("error")))
r=rpc("eth_call",[{"from":senders[0] if senders else P,"to":P,"data":cd("plain(address,uint256)","0x00000000000000000000000000000000000c0de3",1)},bn,{P:{"code":code}}]); res["innerValueNoBalance"]=r
print("probe with no balance tries an inner call with 1 wei to an address with no code:", r.get("result",r.get("error")))
r=rpc("eth_call",[{"from":senders[0] if senders else P,"to":P,"value":"0x1","data":cd("plain(address,uint256)",PM,0)},bn,{P:{"code":code}}]); res["topLevelValue"]=r
print("eth_call that carries value 1 at the top level:", r.get("result",r.get("error")))
r=rpc("eth_estimateGas",[{"from":senders[0] if senders else P,"to":"0x00000000000000000000000000000000000c0de3","value":"0x1"}]); res["estimateValue"]=r
print("eth_estimateGas of a 1 wei transfer from a live sender:", r.get("result",r.get("error")))
json.dump(res,open(out,"w"))
