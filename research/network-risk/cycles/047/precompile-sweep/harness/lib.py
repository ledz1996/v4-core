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
PACE={8453:3.0,4663:3.0}
def rpc(cid,method,params,tag=None,pace=None,timeout=60):
    pace=PACE.get(cid,0.8) if pace is None else pace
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
def ecall(cid,to,data,code,value=0,gas=None,sender=SENDER,tag=None,extra_over=None,timeout=120,feed=False):
    pm=NET[cid]['poolManager']
    call={'from':sender,'to':to,'data':data}
    if value: call['value']=hex(value)
    if gas: call['gas']=hex(gas)
    over={to.lower() if False else to:{'code':'0x'+code}}
    over[sender]={'balance':hex(10**20)}
    if value or feed:
        for k in range(16): over[addr(0xf00d0001+k)]={'code':'0x33ff','balance':hex(12345)}
    if extra_over: over.update(extra_over)
    return rpc(cid,'eth_call',[call,'latest',over],tag=tag,timeout=timeout)
def addr(i): return '0x'+hex(i)[2:].rjust(40,'0')

HOOKN=['beforeInitialize','afterInitialize','beforeAddLiquidity','afterAddLiquidity','beforeRemoveLiquidity','afterRemoveLiquidity','beforeSwap','afterSwap','beforeDonate','afterDonate']
HSEL={'beforeInitialize':'dc98354e','afterInitialize':'6fe7e6eb','beforeAddLiquidity':'259982e5','afterAddLiquidity':'9f9d6cc4','beforeRemoveLiquidity':'21d0ee70','afterRemoveLiquidity':'6c2bbe7e','beforeSwap':'575e24b4','afterSwap':'b47b2fb1','beforeDonate':'b6a8b0fa','afterDonate':'e1b4af69'}
# Hooks.sol required return length: callHook >=32 with selector; afterAdd/afterRemove/afterSwap with returns-delta flag exactly 64; beforeSwap exactly 96
def parse(r,nmisc):
    i=0
    def g(n=1):
        nonlocal i
        v=r[i:i+n]; i+=n; return v if n>1 else v[0]
    d={}
    d['target']='0x'+hex(g())[2:].rjust(40,'0'); d['codesize']=g(); d['codehash']=hex(g())
    d['bal0']={'ok':g(),'rds':g(),'word':g()}
    d['native_pm0']=g(); d['native_R0']=g()
    d['xfer']=[]
    for to in ('R','PM'):
        for amt in (0,1,'max'):
            keys=('ok','rds','word','bal_ok','bal_rds','bal_word','native_pm','native_R')
            x=dict(zip(keys,g(8))); x['to']=to; x['amount']=amt; d['xfer'].append(x)
    d['native_call']=[dict(zip(('ok','rds','native_pm','native_t'),g(4)),value=v) for v in (0,1)]
    d['hook_flags']=g(); d['hook_valid']=g(); d['hooks']=[]
    for n in HOOKN:
        x=dict(zip(('attempted','ok','rds','word'),g(4))); x['name']=n; d['hooks'].append(x)
    d['unlock']=dict(zip(('ok','rds','word'),g(3)))
    d['s3']=dict(zip(('b0ok','b0','b_after_feed','b_after_xfer0','native_pm','fed'),g(6)))
    d['misc']=[dict(zip(('ok','rds','bal_before','bal_after'),g(4))) for _ in range(nmisc)]
    return d
def bal_concl(ok,rds,word,size):
    # Solidity 0.8.26 high-level call with return data: extcodesize check is skipped, the ABI decoder needs
    # success and >=32 bytes (pinned by test/CurrencyProbe.t.sol: precompile 0x04/0x02 return a word, 0x01 and
    # code-less addresses revert). Rebuilt in cycle 47: the draft rule also required size>0, which is wrong for precompiles.
    return word if (ok and rds>=32) else None
def xfer_success(ok,rds,word):
    # Currency.transfer: call ok and ((word==1 and rds>31) or rds==0)
    return bool(ok and ((word==1 and rds>31) or rds==0))
def classify(d):
    sz=d['codesize']; c={}
    b0=bal_concl(d['bal0']['ok'],d['bal0']['rds'],d['bal0']['word'],sz)
    c['balanceOf_PM']=b0
    c['balanceOf_reverts']=b0 is None
    tr=[]
    flags=[]; notes=[]
    prev=b0
    for x in d['xfer']:
        s=xfer_success(x['ok'],x['rds'],x['word'])
        ba=bal_concl(x['bal_ok'],x['bal_rds'],x['bal_word'],sz)
        tr.append({'to':x['to'],'amount':x['amount'],'pm_concludes_success':s,'raw_ok':x['ok'],'rds':x['rds'],'word':x['word'],'balanceOf_after':ba})
        if s and x['amount'] in (1,'max') and x['to']=='R':
            moved_tok = (b0 is not None and ba is not None and ba<b0)
            moved_nat = x['native_pm']<d['native_pm0']
            moved_R = x['native_R']>d['native_R0']
            if not (moved_tok or moved_nat) and b0 is not None:
                flags.append('PAYOUT_WITHOUT_MOVEMENT_BALANCEOF_WORKS')
            if not (moved_tok or moved_nat):
                notes.append('PAYOUT_WITHOUT_MOVEMENT amount=%s (PM concludes transfer success; no balanceOf fall, no PM native fall)'%x['amount'])
        if prev is not None and ba is not None:
            if x['amount']==0 and ba!=prev: flags.append('BALANCEOF_MOVED_BY_ZERO_TRANSFER to=%s %s->%s'%(x['to'],prev,ba))
            if x['amount']==1 and x['to']=='R' and ba!=prev and not (s and ba==prev-1): flags.append('BALANCEOF_MOVED_DIFFERENTLY amount=1 %s->%s ok=%s'%(prev,ba,x['ok']))
            if x['amount']==1 and x['to']=='PM' and ba!=prev: flags.append('BALANCEOF_MOVED_BY_SELF_TRANSFER %s->%s'%(prev,ba))
            if x['amount']=='max' and ba!=prev: flags.append('BALANCEOF_MOVED_BY_MAX_TRANSFER to=%s %s->%s ok=%s'%(x['to'],prev,ba,x['ok']))
        if ba is not None: prev=ba
    c['transfers']=tr
    s3=d['s3']
    if s3['b0ok'] and d['s3']['fed']>0:
        rise=s3['b_after_feed']-s3['b0']
        c['feed_rise']=rise
        if rise>0 and sz>0: flags.append('BALANCEOF_FOLLOWS_FORCEFED_NATIVE +%d (fed %d)'%(rise,s3['fed']))
    if s3['b0ok'] and s3['b_after_xfer0']!=s3['b_after_feed']:
        flags.append('BALANCEOF_CHANGED_BY_XFER0 %s->%s'%(s3['b_after_feed'],s3['b_after_xfer0']))
    for k,m in enumerate(d['misc']):
        if m['bal_after']!=m['bal_before']: flags.append('MISC[%d] balanceOf %s->%s ok=%s'%(k,m['bal_before'],m['bal_after'],m['ok']))
    c['native_call']=[{'value':n['value'],'ok':bool(n['ok']),'rds':n['rds'],'pm_native_delta':n['native_pm']-d['native_pm0']} for n in d['native_call']]
    hk=[]
    for h in d['hooks']:
        if h['attempted']:
            sel=hex(h['word']>>224)[2:].rjust(8,'0') if h['rds']>=4 else None
            hk.append({'name':h['name'],'ok':bool(h['ok']),'rds':h['rds'],'returns_own_selector':sel==HSEL[h['name']]})
    c['hook_callbacks']=hk
    c['hook_valid']=bool(d['hook_valid']); c['hook_flags']=hex(d['hook_flags'])
    c['unlock']={'ok':bool(d['unlock']['ok']),'rds':d['unlock']['rds']}
    c['flags']=flags; c['notes']=notes
    return c
