import sys,json
sys.path.insert(0,'/home/user/v4-core/research/network-risk/cycles/047/precompile-sweep/harness')
from lib import *
cid=42220
REG='0x000000000000000000000000000000000000ce10'
# getAddressForString("FeeCurrencyDirectory")
s=b'FeeCurrencyDirectory'
data='0x'+'2cd9cb41'.replace('2cd9cb41','%s')%'' if False else None
import subprocess
sel=subprocess.check_output(['cast','sig','getAddressForString(string)']).decode().strip()[2:]
data='0x'+sel+w(32)+w(len(s))+s.hex().ljust(64,'0')
r=rpc(cid,'eth_call',[{'to':REG,'data':data},'latest'],tag='celo-registry')
print(r)
dirA='0x'+r['result'][-40:]
sel2=subprocess.check_output(['cast','sig','getCurrencies()']).decode().strip()
r2=rpc(cid,'eth_call',[{'to':dirA,'data':sel2},'latest'],tag='celo-fee-currencies')
print(r2)
b=bytes.fromhex(r2['result'][2:]); n=int.from_bytes(b[32:64],'big')
cur=['0x'+b[64+32*i+12:64+32*i+32].hex() for i in range(n)]
sel3=subprocess.check_output(['cast','sig','getCurrencyConfig(address)']).decode().strip()
out={'directory':dirA,'currencies':cur,'config':{}}
for c in cur:
    r3=rpc(cid,'eth_call',[{'to':dirA,'data':sel3+a(c)},'latest'],tag='celo-currency-config')
    out['config'][c]=r3.get('result',str(r3))
json.dump(out,open(W+'/results/celo_fee_currencies.json','w'),indent=1)
print(json.dumps(out,indent=1))
