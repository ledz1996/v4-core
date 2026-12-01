# Verifier's own eth_call runner (no shared code). Usage: ethcall.py <rpc> <pm> <outfile>
import json, sys, urllib.request, hashlib
rpc, pm, outf = sys.argv[1], sys.argv[2], sys.argv[3]
code = json.load(open(sys.argv[4]))['deployedBytecode']['object']
DRV = '0x000000000000000000000000000000000d71e500'
def call(method, params):
    req = urllib.request.Request(rpc, data=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode(),
                                 headers={'content-type':'application/json','user-agent':'curl/8'})
    return json.load(urllib.request.urlopen(req, timeout=60))
def sel(sig):
    import subprocess
    return subprocess.check_output(['cast','sig',sig]).decode().strip()
res = {'rpc': rpc, 'pm': pm}
res['clientBefore'] = call('web3_clientVersion', [])
blk = call('eth_getBlockByNumber', ['latest', False])['result']
res['block'] = {'number': int(blk['number'],16), 'hash': blk['hash']}
rc = call('eth_getCode', [pm, blk['number']])['result']
res['pmCodeLen'] = (len(rc)-2)//2
b = bytes.fromhex(rc[2:]); res['pmCodeSha256_masked13606_13637'] = hashlib.sha256(b[:13606] + b'\0'*32 + b[13638:]).hexdigest() if len(b) > 13638 else None
s = sel('run(address,uint8)')
res['runs'] = {}
for w in range(4):
    data = s + pm[2:].lower().rjust(64,'0') + hex(w)[2:].rjust(64,'0')
    r = call('eth_call', [{'from':'0x00000000000000000000000000000000000c0ffe','to':DRV,'data':data,'gas':hex(25_000_000)}, blk['number'], {DRV:{'code':code}}])
    res['runs'][w] = r.get('result', r.get('error'))
res['clientAfter'] = call('web3_clientVersion', [])
json.dump(res, open(outf,'w'), indent=1)
print(json.dumps({k: (v if k!='runs' else {kk:str(vv)[:80] for kk,vv in v.items()}) for k,v in res.items()}, indent=1))
