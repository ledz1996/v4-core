import json,ssl,time,urllib.request,os,sys,hashlib
W='/home/user/v4-core/research/network-risk/cycles/047/precompile-sweep'
H=W+'/harness'
NET={n['chainId']:n for n in json.load(open('/home/user/v4-core/research/network-risk/state/networks.json'))['networks']}
DRIVER=open(H+'/driver.hex').read().strip().replace('0x','')
SCANNER=open(H+'/scanner.hex').read().strip().replace('0x','')
SEL_RUN='f7723a19'; SEL_SCAN='1ac646b3'
SENDER='0x00000000000000000000000000000000000a11ce'
RECIP='0x1111111111111111111111111111111111111111'
_ctx=ssl.create_default_context(cafile='/root/.ccr/ca-bundle.crt')
_last={}
BLOCKED={}
def rpc(cid,method,params,tag=None,pace=0.4,timeout=60):
    url=NET[cid]['rpc']
    if (cid,method) in BLOCKED: return {'error':'blocked-earlier:'+BLOCKED[(cid,method)]}
    dt=time.time()-_last.get(cid,0)
    if dt<pace: time.sleep(pace-dt)
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    req=urllib.request.Request(url,data=body,headers={"Content-Type":"application/json","User-Agent":"curl/8"})
    try:
        r=json.loads(urllib.request.urlopen(req,timeout=timeout,context=_ctx).read())
    except urllib.error.HTTPError as e:
        r={'error':'HTTP %s'%e.code}
        if e.code in (403,429,401): BLOCKED[(cid,method)]='HTTP %s'%e.code
    except Exception as e:
        r={'error':str(e)}
    _last[cid]=time.time()
    os.makedirs(W+'/raw',exist_ok=True)
    with open(W+'/raw/rpc_%d.jsonl'%cid,'a') as f:
        f.write(json.dumps({'method':method,'tag':tag,'params':params if len(json.dumps(params))<4000 else '[%d bytes, driver override elided]'%len(json.dumps(params)),'resp':r if len(json.dumps(r))<20000 else {'len':len(json.dumps(r)),'head':json.dumps(r)[:2000]}})+'\n')
    return r
def w(x): return hex(x)[2:].rjust(64,'0')
def a(x): return x.lower().replace('0x','').rjust(64,'0')
def enc_run(targets,recip,misc,g):
    # (address[] targets, address recipient, bytes[] misc, uint256 g)
    t=w(len(targets))+''.join(a(x) for x in targets)
    mb=[]
    for m in misc:
        b=bytes.fromhex(m.replace('0x','')); pad=(-len(b))%32
        mb.append(w(len(b))+b.hex()+'00'*pad)
    off=32*len(misc); offs=[]; body=''
    for x in mb:
        offs.append(w(off+0)); off+=len(x)//2
    # offsets relative to start of elements area (after length word)
    offs=[];cur=32*len(misc)
    for x in mb: offs.append(w(cur)); cur+=len(x)//2
    m=w(len(misc))+''.join(offs)+''.join(mb)
    head_len=4*32
    o1=head_len; o2=head_len+len(t)//2
    return '0x'+SEL_RUN+w(o1)+a(recip)+w(o2)+w(g)+t+m
def enc_scan(targets,g):
    return '0x'+SEL_SCAN+w(64)+w(g)+w(len(targets))+''.join(a(x) for x in targets)
def dec_arr2(h):
    b=bytes.fromhex(h.replace('0x',''))
    W=lambda o:int.from_bytes(b[o:o+32],'big')
    base=W(0); n=W(base); out=[]
    for i in range(n):
        eo=base+32+W(base+32+32*i)
        ln=W(eo); out.append([W(eo+32+32*j) for j in range(ln)])
    return out
def ecall(cid,to,data,code,value=0,gas=None,sender=SENDER,tag=None,extra_over=None,timeout=120):
    pm=NET[cid]['poolManager']
    call={'from':sender,'to':to,'data':data}
    if value: call['value']=hex(value)
    if gas: call['gas']=hex(gas)
    over={to.lower() if False else to:{'code':'0x'+code}}
    over[sender]={'balance':hex(10**20)}
    if extra_over: over.update(extra_over)
    return rpc(cid,'eth_call',[call,'latest',over],tag=tag,timeout=timeout)
def addr(i): return '0x'+hex(i)[2:].rjust(40,'0')
