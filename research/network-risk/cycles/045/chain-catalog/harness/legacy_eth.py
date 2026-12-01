import sys,json,re
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
DEAD='0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000'
N=load(); out={}
for cid in [10,7777777]:
    url=N[cid]['rpc']; pm=N[cid]['poolManager']
    blk=rpc(url,'eth_blockNumber',[])['result']
    code=rpc(url,'eth_getCode',[DEAD,blk])['result']
    # PUSH4 selectors
    sels=sorted(set(re.findall(r'63([0-9a-f]{8})(?:14|81|80)',code[2:])))
    # proper scan
    b=bytes.fromhex(code[2:]); s=set(); i=0
    while i<len(b):
        op=b[i]
        if op==0x63 and i+5<len(b) and b[i+5] in (0x14,0x81,0x80,0x1a): s.add(b[i+1:i+5].hex())
        i+= (op-0x5f)+1 if 0x60<=op<=0x7f else 1
    r={'block':blk,'codelen':len(b),'selectors':sorted(s)}
    ex='0x'+'11'*20
    # simulated calls from the PoolManager (eth_call only; no tx)
    r['balanceOf(PM)']=call(cid,DEAD,SEL['balanceOf']+pad(pm),block=blk)
    r['native(PM)']=bal(cid,pm,blk)
    r['transfer_1wei_PM_to_x']=call(cid,DEAD,'0xa9059cbb'+pad(ex)+hex(1)[2:].rjust(64,'0'),frm=pm,block=blk)
    r['transfer_0_PM_to_x']=call(cid,DEAD,'0xa9059cbb'+pad(ex)+'0'*64,frm=pm,block=blk)
    r['transferFrom']=call(cid,DEAD,'0x23b872dd'+pad(pm)+pad(ex)+hex(1)[2:].rjust(64,'0'),frm=ex,block=blk)
    r['mint']=call(cid,DEAD,'0x40c10f19'+pad(ex)+hex(1)[2:].rjust(64,'0'),frm=ex,block=blk)
    r['approve']=call(cid,DEAD,'0x095ea7b3'+pad(ex)+hex(1)[2:].rjust(64,'0'),frm=pm,block=blk)
    r['balanceOf(0x1111..)']=call(cid,DEAD,SEL['balanceOf']+pad(ex),block=blk); r['native(0x1111..)']=bal(cid,ex,blk)
    # does it accept value
    r['call_with_value_balanceOf']=call(cid,DEAD,SEL['balanceOf']+pad(pm),frm=pm,value='0x1',block=blk)
    out[cid]=r; print(cid,json.dumps(r,indent=1))
json.dump(out,open('raw/legacy_eth_dead0000.json','w'),indent=1)
