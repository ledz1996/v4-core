# Read-only eth_call: measure gas forwarded by CALL(gas=GAS) to a callee that returns GAS.
# Caller stores GAS at 0x20 before building the call, callee returns its GAS into 0x00. Returns (g_parent, g_child).
import json,urllib.request,sys,time
d={n['name']:n for n in json.load(open('/home/user/v4-core/research/network-risk/state/networks.json'))['networks']}
CALLER='0x00000000000000000000000000000000c0ffee01'; CALLEE='0x00000000000000000000000000000000c0ffee02'
callee='0x5a5f5260205ff3'                      # GAS PUSH0 MSTORE PUSH1 32 PUSH0 RETURN
caller='0x5a602052'+'6020'+'5f5f5f5f'+'73'+CALLEE[2:]+'5a'+'f1'+'50'+'60405ff3'  # GAS PUSH1 0x20 MSTORE; CALL(GAS,callee,0,0,0,0,32); POP; RETURN(0,64)
def call(rpc,gas):
    body={'jsonrpc':'2.0','id':1,'method':'eth_call','params':[{'from':'0x00000000000000000000000000000000000000aa','to':CALLER,'gas':hex(gas)},'latest',{CALLER:{'code':caller},CALLEE:{'code':callee}}]}
    r=json.loads(urllib.request.urlopen(urllib.request.Request(rpc,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','User-Agent':'curl/8'}),timeout=30).read())
    if 'result' not in r: return r
    x=r['result'][2:]; child=int(x[:64],16); parent=int(x[64:128],16); return parent,child
out={}
for name in sys.argv[2:]:
    try: p,c=call(d[name]['rpc'],int(sys.argv[1]))
    except Exception as e: print(name,'ERR',str(e)[:200]); out[name]=str(e)[:200]; continue
    # after GAS@G0: PUSH1(3) MSTORE(3+6 mem) PUSH1(3) 4xPUSH0(8) PUSH20(3) GAS(2) CALL cold(2600) -> avail; child gets avail - avail//64 ; callee GAS costs 2
    # Offsets calibrated on the Ethereum control (child GAS reading equals the 63/64 prediction with cold CALL = 2600).
    res={}
    for cold in (2600,10100):
        avail=p-2-3-9-3-8-3-2-cold
        res[cold]={'63/64':avail-avail//64,'98/100':avail-avail*2//100}
    m=[f'{r} cold={k}' for k,v in res.items() for r,x in v.items() if x==c]
    out[name]={'g_parent_at_GAS':p,'g_child_at_GAS':c,'predictions':res,'match':m or ['neither']}
    print(name,out[name],flush=True); time.sleep(0.5)
json.dump(out,open('/home/user/v4-core/research/network-risk/cycles/047/engine-map/results/callgas_probe.json','w'),indent=1)
