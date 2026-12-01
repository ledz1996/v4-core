# Plant faults in proof material and header for scripts/mptv.py; count how many the verifier rejects.
import sys, json, random
sys.path.insert(0, sys.argv[1]); import mptv as M
from eth_hash.auto import keccak as K
u="https://arc-rpc.publicnode.com"; A="0x8366a39CC670B4001A1121B8F6A443A643e40951"
b=M.call(u,"eth_getBlockByNumber",["latest",False]); n=b["number"]
pr=M.call(u,"eth_getProof",[A,["0x"+"00"*32],n])
root=M.B(b["stateRoot"]); ap=[M.B(x) for x in pr["accountProof"]]
ok=M.walk(root,K(M.B(A)),ap); assert ok
res={"block":int(n,16),"headerOk":M.header_hash(b)[0]==b["hash"]}
rnd=random.Random(41); caught=0; total=0
for t in range(40):
    p=[bytearray(x) for x in ap]; k=rnd.randrange(len(p)); j=rnd.randrange(len(p[k])); p[k][j]^=1<<rnd.randrange(8)
    total+=1
    try:
        r=M.walk(root,K(M.B(A)),[bytes(x) for x in p]); 
        if r!=ok: caught+=1  # value change visible
    except Exception: caught+=1
res["accountProofBitflips"]=[caught,total]
# header field faults
hc=0
for f in ["stateRoot","timestamp","gasUsed","extraData","parentBeaconBlockRoot","requestsHash"]:
    h=dict(b); v=h[f]; h[f]=v[:-1]+("1" if v[-1]!="1" else "2") if len(v)>3 else "0x1"
    hc+= M.header_hash(h)[0]!=b["hash"]
res["headerFieldFaults"]=[hc,6]
# wrong key: a different address must not yield the same account
try: r=M.walk(root,K(M.B("0x"+"11"*20)),ap); res["wrongKeyRejected"]= r!=ok
except Exception: res["wrongKeyRejected"]=True
print(json.dumps(res))
