#!/usr/bin/env python3
# Arc 5042: prove the fee parameters of ProtocolConfig and the gas values ring of SystemAccounting at one block,
# then check a run of headers against them and against the Python model of the fee rule.
# usage: fee_proof.py OUT.json RUN PROOF_ENDPOINT [OTHER_ENDPOINT ...]
import sys, json, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpt import *
import feemodel as fm
out=sys.argv[1]; RUN=int(sys.argv[2]); P=sys.argv[3]; OTHERS=sys.argv[4:]
_rpc=mkrpc(P)
def rpc(m,p):
    time.sleep(0.15); return _rpc(m,p)
PC="0x3600000000000000000000000000000000000001"; SA="0x1800000000000000000000000000000000000002"
base=0x668f09ce856848ead6cb1ddee963f15ef833cea8958030868f867aec84385200
named={"feeParams.packed":hex(base),"feeParams.minBaseFee":hex(base+1),"feeParams.maxBaseFee":hex(base+2),"feeParams.blockGasLimit":hex(base+3),
 "deprecatedSlot":hex(base+4),
 "controller":"0x958f8fec699b51a1249f513eceda5429078000657f74abd1721bba363087af00",
 "owner":"0x9016d09d72d40fdae2fd8ceac6b6234c7706214fd39c1cd1e609a0528c199300",
 "pendingOwner":"0x237e158222e3e6968b72b9db0d8043aacf074ad9f650f0d1606b4d82ee432c00",
 "proxyAdmin":"0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103",
 "implementation":"0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc",
 "pausableSlot":"0x0642d7922329a434cf4fd17a3c95eb692c24fd95f9f94d0b55420a5d895f4a00"}
ring=["0x"+k((i).to_bytes(32,'big')+(1).to_bytes(32,'big')).hex() for i in range(64)]
import urllib.request
def batch(calls):
    req=urllib.request.Request(P,data=json.dumps([{"jsonrpc":"2.0","id":i,"method":m,"params":p} for i,(m,p) in enumerate(calls)]).encode(),headers={"content-type":"application/json","user-agent":"curl/8"})
    r=json.loads(urllib.request.urlopen(req,timeout=60).read()); return [x for x in sorted(r,key=lambda x:x["id"])]
def check(h, addr, r):
    leaf=walk(hb(h["stateRoot"]),hb(addr),r["accountProof"])
    acc,_=rlp_dec(leaf); vals={}
    for sp in r["storageProof"]:
        v=walk(acc[2], bytes.fromhex(sp["key"][2:].rjust(64,'0')), sp["proof"])
        vals["0x"+sp["key"][2:].rjust(64,'0')]=int.from_bytes(rlp_dec(v)[0],'big') if v else 0
    return {"nonce":int.from_bytes(acc[0],'big'),"balance":int.from_bytes(acc[1],'big'),"codeHash":acc[3].hex(),"slots":vals}
# one batch at the tag "latest": header and both proofs. The proofs must walk from the state root of that header,
# otherwise the head moved inside the batch and the batch is taken again.
for attempt in range(30):
    time.sleep(0.5)
    try:
        r=batch([("eth_getBlockByNumber",["latest",False]),("eth_getProof",[PC,list(named.values()),"latest"]),("eth_getProof",[SA,ring,"latest"])])
        h=r[0]["result"]; rawa=r[1]["result"]; rawb=r[2]["result"]
        a=check(h,PC,rawa); b=check(h,SA,rawb); bn=h["number"]; break
    except Exception as e:
        if "429" in repr(e) or "403" in repr(e): raise SystemExit("refused by the proof endpoint, not asked again: "+repr(e)[:120])
        print("retry",attempt,repr(e)[:120])
else: raise SystemExit("no consistent batch")
assert header_hash(h)==h["hash"], "header hash"
N=int(bn,16)
pc={n:a["slots"]["0x"+s[2:].rjust(64,'0')] for n,s in named.items()}
packed=pc["feeParams.packed"]
fp={"alpha":packed&(2**64-1),"kRate":(packed>>64)&(2**64-1),"iem":(packed>>128)&(2**64-1),"min":pc["feeParams.minBaseFee"],"max":pc["feeParams.maxBaseFee"]}
print("proof block",N,"hash",h["hash"],"header hash rebuilt ok; stateRoot",h["stateRoot"])
print("ProtocolConfig proven: nonce",a["nonce"],"balance",a["balance"],"codeHash",a["codeHash"])
for n,v in pc.items(): print("   ",n,hex(v), v if v<2**70 else "")
print("fee params decoded",fp,"blockGasLimit",pc["feeParams.blockGasLimit"])
gv={}
for i,s in enumerate(ring):
    v=b["slots"][s]; gv[i]={"gasUsed":v&(2**64-1),"smoothed":(v>>64)&(2**64-1),"nextBaseFee":(v>>128)&(2**64-1)}
# headers N-RUN..N from the proof endpoint, hashes compared on the other endpoints
hdrs={N:h}; wrong_number=0
HURL=os.environ.get("HEADERS_URL",P); _h=mkrpc(HURL)
def hrpc(m,p):
    time.sleep(0.2); return _h(m,p)
for n in range(N-RUN,N):
    for _ in range(5):
        try:
            x=hrpc("eth_getBlockByNumber",[hex(n),False])["result"]
            if x and int(x["number"],16)==n: break
            if x: wrong_number+=1; x=None   # the endpoint answered with a block of another height
        except Exception as e: time.sleep(1)
        time.sleep(0.5)
    hdrs[n]=x
res={"linked":True,"hashOk":True,"baseFeeEqParentExtra":0,"gasUsedEqProven":0,"extraEqProvenNext":0,"modelSmoothedOk":0,"modelNextOk":0,"rows":[],"bad":[]}
prev=None
for n in range(N-RUN,N+1):
    x=hdrs[n]
    if header_hash(x)!=x["hash"]: res["hashOk"]=False; res["bad"].append((n,"hash"))
    if prev is not None and x["parentHash"]!=prev["hash"]: res["linked"]=False; res["bad"].append((n,"link"))
    g=gv[n%64]; ex=bytes.fromhex(x["extraData"][2:]); exv=int.from_bytes(ex,'big') if len(ex)==8 else None
    row={"n":n,"baseFee":int(x["baseFeePerGas"],16),"gasUsed":int(x["gasUsed"],16),"gasLimit":int(x["gasLimit"],16),"extraNext":exv,"miner":x["miner"],"ring":g,"timestamp":int(x["timestamp"],16)}
    if prev is not None:
        pe=bytes.fromhex(prev["extraData"][2:])
        if int.from_bytes(pe,'big')==row["baseFee"]: res["baseFeeEqParentExtra"]+=1
        else: res["bad"].append((n,"basefee!=parent extra"))
    if g["gasUsed"]==row["gasUsed"]: res["gasUsedEqProven"]+=1
    else: res["bad"].append((n,"gasUsed"))
    if g["nextBaseFee"]==exv: res["extraEqProvenNext"]+=1
    else: res["bad"].append((n,"extra"))
    if n>N-RUN:
        ps=gv[(n-1)%64]["smoothed"]
        s,nb,raw=fm.next_values(ps,row["gasUsed"],row["gasLimit"],row["baseFee"],fp)
        row["model"]={"smoothed":s,"next":nb,"raw":raw}
        if s==g["smoothed"]: res["modelSmoothedOk"]+=1
        else: res["bad"].append((n,"model smoothed",s,g["smoothed"]))
        if nb==g["nextBaseFee"]: res["modelNextOk"]+=1
        else: res["bad"].append((n,"model next",nb,g["nextBaseFee"]))
    res["rows"].append(row); prev=x
# cross-check block hashes on other operators
cross={}
for u in OTHERS:
    r2=mkrpc(u); same=diff=miss=0
    for n in (N-RUN, N-RUN//2, N-5, N-1, N):
        try:
            time.sleep(0.3); y=r2("eth_getBlockByNumber",[hex(n),False]).get("result")
            if y is None: miss+=1
            elif y["hash"]==hdrs[n]["hash"] and header_hash(y)==y["hash"] and y["stateRoot"]==hdrs[n]["stateRoot"]: same+=1
            else: diff+=1
        except Exception as e: miss+=1
    try: fin=r2("eth_getBlockByNumber",["finalized",False]).get("result"); finn=int(fin["number"],16) if fin else None
    except Exception as e: finn=str(e)[:80]
    cross[u]={"same":same,"different":diff,"missing":miss,"finalizedNumber":finn}
rows=res["rows"]
print("headers",N-RUN,"to",N,": hashes rebuilt",res["hashOk"],"parent links",res["linked"])
print("baseFee == parent extraData:",res["baseFeeEqParentExtra"],"of",RUN)
print("header gasUsed == proven ring gasUsed:",res["gasUsedEqProven"],"of",RUN+1)
print("header extraData == proven ring nextBaseFee:",res["extraEqProvenNext"],"of",RUN+1)
print("model smoothed == proven:",res["modelSmoothedOk"],"of",RUN," model next base fee == proven:",res["modelNextOk"],"of",RUN)
print("base fee min",min(r["baseFee"] for r in rows),"max",max(r["baseFee"] for r in rows),"gasUsed min",min(r["gasUsed"] for r in rows),"max",max(r["gasUsed"] for r in rows),"gasLimit",{r["gasLimit"] for r in rows})
print("raw (unclamped) next fee from model: min",min(r["model"]["raw"] for r in rows if "model" in r),"max",max(r["model"]["raw"] for r in rows if "model" in r))
print("miners",{r["miner"] for r in rows})
print("headers taken from",HURL,"answers with a block of another height (asked again):",wrong_number); print("bad",res["bad"][:10]); print("cross",cross)
json.dump({"endpoint":P,"headersFrom":HURL,"wrongNumberAnswers":wrong_number,"block":N,"header":h,"protocolConfig":{"proven":a,"named":{n:hex(v) for n,v in pc.items()},"rawProof":rawa},"systemAccounting":{"proven":b,"rawProof":rawb},"feeParams":fp,"headers":[hdrs[n] for n in range(N-RUN,N+1)],"result":res,"cross":cross},open(out,"w"))
