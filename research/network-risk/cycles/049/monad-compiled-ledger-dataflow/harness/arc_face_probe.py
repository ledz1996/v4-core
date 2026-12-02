# Read-only Arc probe + exact arithmetic for the "sub-unit native credited as a full face unit" question.
import json, sys, urllib.request, time
RPC="https://rpc.mainnet.arc.io"; FACE="0x3600000000000000000000000000000000000000"
PM="0x8366a39CC670B4001A1121B8F6A443A643e40951"
ADDRS=[PM,"0x000000000022D473030F116dDEE9F6B43aC78BA3","0x4fcA4a51Ab4F23A7447b3284fBd7D73289A89Fb1","0xbca30b5429935205037069cf5b8a165f55d05a75"]
log=open(sys.argv[1],"w")
def rpc(m,p):
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode()
    r=json.load(urllib.request.urlopen(urllib.request.Request(RPC,body,{"Content-Type":"application/json","User-Agent":"rpc-client"}),timeout=30))
    log.write(json.dumps({"m":m,"p":p,"r":r})+"\n"); time.sleep(0.4); return r["result"]
assert int(rpc("eth_chainId",[]),16)==5042
blk=rpc("eth_getBlockByNumber",["latest",False]); bn=blk["number"]; base=int(blk["baseFeePerGas"],16)
dec=int(rpc("eth_call",[{"to":FACE,"data":"0x313ce567"},bn]),16)
rows=[]
for a in ADDRS:
    nat=int(rpc("eth_getBalance",[a,bn]),16)
    face=int(rpc("eth_call",[{"to":FACE,"data":"0x70a08231"+a[2:].lower().rjust(64,"0")},bn]),16)
    rows.append({"addr":a,"native":nat,"face":face,"floor_ok":face==nat//10**12,"remainder":nat%10**12})
# exact model of one self-made round (take native 1, sync face, push 1 wei, settle, take face 1, repay native 1)
U=10**12
def round_(N):
    N-=1                      # take(native,1): attacker native delta -1, receives 1 wei
    snap=N//U                 # sync(face)
    N+=1                      # SELFDESTRUCT push 1 wei
    paid=N//U-snap            # settle(): face credited
    N-=paid*U                 # take(face,paid) moves paid*1e12 wei native
    N+=1                      # settle{value:1} repays native delta
    return N, paid*U+1-1-1    # attacker net wei: +1 +paid*U -1 push -1 repay
for N0 in [0, 5*U, 5*U+7, 10**24]:
    pass
N=10**24; N1,g=round_(N)
res={"block":bn,"baseFee":base,"decimals":dec,"rows":rows,
     "round_from_multiple":{"N0":N,"N1":N1,"pm_loss":N-N1,"attacker_gain_before_gas":g},
     "round_from_nonmultiple":dict(zip(["N1","gain"],round_(10**24+5))),
     "gas_per_round_c47":66776,"cost_per_round_wei":66776*base,"cost_over_gain":66776*base/g,
     "rounds_per_30M_block":30_000_000//66776,"loss_per_block_wei":(30_000_000//66776)*(N-N1)}
print(json.dumps(res,indent=1))
