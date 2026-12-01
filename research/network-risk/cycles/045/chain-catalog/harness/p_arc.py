import sys,json,hashlib
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/045/chain-catalog/harness')
from rpc import *
N=load(); cid=5042; url=N[cid]['rpc']; pm=N[cid]['poolManager']
blk=rpc(url,'eth_blockNumber',[])['result']; out={'block':blk,'pm':pm}
F='0x3600000000000000000000000000000000000000'
def amt(x): return hex(x)[2:].rjust(64,'0')
c=rpc(url,'eth_getCode',[F,blk])['result']; out['face_codelen']=(len(c)-2)//2; out['face_codesha']=hashlib.sha256(bytes.fromhex(c[2:])).hexdigest()[:16]
for k in ['name','symbol','decimals','totalSupply']: out[k]=call(cid,F,SEL[k],block=blk)
out['balanceOf(PM)']=call(cid,F,SEL['balanceOf']+pad(pm),block=blk); out['native(PM)']=bal(cid,pm,blk)
ex='0x'+'11'*20
out['transfer_1unit_PM_to_x']=call(cid,F,'0xa9059cbb'+pad(ex)+amt(1),frm=pm,block=blk)
out['transfer_1unit_PM_to_x_with_value']=call(cid,F,'0xa9059cbb'+pad(ex)+amt(1),frm=pm,value='0x1',block=blk)
out['transfer_to_zero']=call(cid,F,'0xa9059cbb'+pad('0x'+'00'*20)+amt(1),frm=pm,block=blk)
for a in ['0x1800000000000000000000000000000000000000','0x1800000000000000000000000000000000000001','0x1800000000000000000000000000000000000002','0x1800000000000000000000000000000000000003','0x1800000000000000000000000000000000000004','0xffffFFFfFFffffffffffffffFfFFFfffFFFfFFfE','0x522fAf9A91c41c443c66765030741e4AaCe147D0','0x5294E9927c3306DcBaDb03fe70b92e01cCede505']:
    c=rpc(url,'eth_getCode',[a,blk])['result']
    out['code_'+a]=len(c)//2-1
    out['balanceOf_'+a]=call(cid,a,SEL['balanceOf']+pad(pm),block=blk)[:200]
    out['transfer_'+a]=call(cid,a,'0xa9059cbb'+pad(ex)+amt(0),frm=pm,block=blk)[:200]
print(json.dumps(out,indent=1)); json.dump(out,open('raw/arc_face.json','w'),indent=1)
