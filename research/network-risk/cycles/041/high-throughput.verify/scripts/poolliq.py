# For each PoolManager Initialize log, read Pool.State.liquidity (slot keccak(id . 6) + 3) at a block; report max.
import sys, json, urllib.request
from concurrent.futures import ThreadPoolExecutor
url, pm, blk, inp, out = sys.argv[1:6]
import subprocess
def slot(pid):
    base = subprocess.check_output(['cast','keccak', pid + (6).to_bytes(32,'big').hex()]).decode().strip()
    return hex(int(base,16)+3)
def rpc(m,p):
    r=urllib.request.Request(url,json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode(),{"content-type":"application/json","user-agent":"curl/8"})
    return json.load(urllib.request.urlopen(r,timeout=60))["result"]
ids = sorted({l['topics'][1] for l in json.load(open(inp))['logs']})
def f(pid): return pid, int(rpc("eth_getStorageAt",[pm,slot(pid),blk]),16)
with ThreadPoolExecutor(8) as ex: res = dict(ex.map(f, ids))
big = {k:v for k,v in res.items() if v >= 2**96}
json.dump({"block":blk,"pools":len(ids),"liquidity":res,"atLeast2^96":big}, open(out,"w"))
print("pools", len(ids), "max", max(res.values()), "max/2^96", max(res.values())/2**96, ">=2^96", len(big))
