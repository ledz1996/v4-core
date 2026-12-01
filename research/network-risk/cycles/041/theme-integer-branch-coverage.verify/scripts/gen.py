# Own generator (seed 4141) of src shaped operands, with a Knuth D emulator (64 bit limbs) used only to
# direct operands at the add-back arm and record which (n, digit, addback) events each vector takes.
import random, json, sys
B=1<<64; M=(1<<256)-1; Q96=1<<96; Q128=1<<128
MINP=4295128739; MAXP=1461446703485210103287273052203988822378723970342
def limbs(x,k): return [(x>>(64*i))&(B-1) for i in range(k)]
def nl(x):
    n=0
    while x: n+=1; x>>=64
    return n
def knuth(u_int, d_int, ev):
    n=nl(d_int)
    if n<2: return
    s=64-d_int.bit_length()%64 if d_int.bit_length()%64 else 0
    d=limbs(d_int<<s,n); m=max(nl(u_int),n)
    u=limbs(u_int<<s,m+1)
    dh,dl=d[n-1],d[n-2]
    for j in range(m-n,-1,-1):
        u2,u1,u0=u[j+n],u[j+n-1],u[j+n-2]
        if u2>=dh: qhat=B-1
        else:
            qhat,rhat=divmod(u2*B+u1,dh)
            if qhat*dl > rhat*B+u0: qhat-=1
        W=sum(u[j+i]<<(64*i) for i in range(n+1)); dv=sum(d[i]<<(64*i) for i in range(n))
        r=W-qhat*dv; ab=r<0
        if ab: qhat-=1; r+=dv
        ev.add((n,j,ab))
        for i in range(n+1): u[j+i]=(r>>(64*i))&(B-1)
rng=random.Random(4141)
vecs=[]; events={}
def add(op,args,src):
    ev=set()
    if op in('DIV','MOD'): 
        if args[1]: knuth(args[0],args[1],ev)
    elif op=='MULMOD':
        if args[2]: knuth(args[0]*args[1],args[2],ev)
    vecs.append({'op':op,'args':[hex(a) for a in args],'src':src,'ev':sorted(ev)})
    for e in ev: events[str(e)]=events.get(str(e),0)+1
def rp(): 
    r=rng.random()
    return rng.choice([MINP,MAXP,MINP+1,MAXP-1,Q96]) if r<.1 else rng.randrange(MINP,MAXP) if r<.6 else rng.randrange(MINP,1<<rng.randrange(33,161)) if True else 0
def rL(): return rng.choice([1,2,(1<<128)-1,(1<<127),rng.randrange(1,1<<rng.randrange(1,129))])
def mulDivOps(a,b,d,src,up=False):
    add('MULMOD',[a,b,M],src+' FullMath.sol:24')
    p0=a*b&M; mm=a*b%M; p1=(mm-p0-(1 if mm<p0 else 0))&M
    if d<=p1: return
    if p1==0: add('DIV',[p0,d],src+' FullMath.sol:35')
    else:
        add('MULMOD',[a,b,d],src+' FullMath.sol:48')
        tw=(-d)&d; add('DIV',[d,tw],src+' FullMath.sol:62'); add('DIV',[(p0-(a*b%d))&M,tw],src+' FullMath.sol:67'); add('DIV',[(-tw)&M,tw],src+' FullMath.sol:73')
    if up: add('MULMOD',[a,b,d],src+' FullMath.sol:112')
# random shapes
for i in range(3000):
    L=rL(); p=rp(); n1=L<<96; amt=rng.randrange(1,1<<rng.randrange(1,257))
    pr=amt*p
    if pr<=M and n1+pr<=M: mulDivOps(n1,p,n1+pr,'SqrtPriceMath.sol:47',True)
    else: 
        den=(n1//p)+amt
        if den<=M: add('DIV',[n1,den],'SqrtPriceMath.sol:52 UnsafeMath.sol:14'); add('MOD',[n1,den],'UnsafeMath.sol:14')
    if n1>pr: mulDivOps(n1,p,n1-pr,'SqrtPriceMath.sol:71',True)
    a1=rng.randrange(1,1<<rng.randrange(1,161))
    add('DIV',[a1<<96,L],'SqrtPriceMath.sol:96'); add('MOD',[a1<<96,L],'SqrtPriceMath.sol:104 UnsafeMath.sol:14')
    a2=rng.randrange(1<<160,1<<256); mulDivOps(a2,Q96,L,'SqrtPriceMath.sol:97/105',True)
    pa,pb=sorted([rp(),rp()]); 
    if pa<pb:
        mulDivOps(n1,pb-pa,pb,'SqrtPriceMath.sol:208-209',True)
        r=n1*(pb-pa)//pb
        if r<=M: add('DIV',[r,pa],'SqrtPriceMath.sol:209'); add('MOD',[r,pa],'SqrtPriceMath.sol:208 UnsafeMath.sol:14')
        mulDivOps(L,pb-pa,Q96,'SqrtPriceMath.sol:250'); add('MULMOD',[L,pb-pa,Q96],'SqrtPriceMath.sol:252')
    fee=rng.choice([0,1,100,500,3000,10000,999999,rng.randrange(0,10**6)]); amt=rng.randrange(1,1<<rng.randrange(1,256))
    mulDivOps(amt,10**6-fee,10**6,'SwapMath.sol:65')
    if fee<10**6: mulDivOps(amt,fee,10**6-fee,'SwapMath.sol:74/104',True)
    fg=rng.randrange(0,1<<256); mulDivOps(fg,L,Q128,'Position.sol:94')
    fa=rng.randrange(0,1<<127); add('DIV',[fa*Q128,L],'Pool.sol:405/474/477 UnsafeMath.sol:26')
# directed: add-back at top digit of MULMOD(n1,p,d) with d = n1 + amount*p (FullMath.sol:48/:112 from SqrtPriceMath.sol:47)
hits=0;tries=0
while hits<400 and tries<200000:
    tries+=1
    L=rng.randrange(1<<64,1<<128); p=rng.randrange(MINP,1<<rng.randrange(40,121)); n1=L<<96; X=n1*p
    n=4; 
    # choose d with 4 limbs, above X>>256 ; target top digit k
    k=rng.randrange(2,B); target=(X>>(64*rng.randrange(0,2)))//k+1+rng.randrange(0,1<<rng.randrange(1,100))
    if target.bit_length()<=192 or target>M or target<=n1: continue
    amt=-(-(target-n1)//p); d=n1+amt*p
    if d>M or d<=(X>>256): continue
    ev=set(); knuth(X,d,ev)
    if any(e[2] for e in ev): hits+=1; mulDivOps(n1,p,d,'SqrtPriceMath.sol:47 directed add-back',True)
# directed: DIV(a<<96, L) and DIV(fa*Q128, L), numerator free: N = k*L*B^j - r
h2=0;t2=0
while h2<400 and t2<200000:
    t2+=1
    L=rng.randrange(1<<64,1<<128) if rng.random()<.7 else rng.randrange(1<<128,1<<192)
    j=rng.randrange(0,3); k=rng.randrange(2,B); r=rng.randrange(1,1<<rng.randrange(1,128))
    N=k*L*(B**j)-r
    for (sh,src) in [(96,'SqrtPriceMath.sol:96'),(128,'Pool.sol:474 UnsafeMath.sol:26')]:
        a=N>>sh; Nn=a<<sh
        if a==0 or Nn>M: continue
        ev=set(); knuth(Nn,L,ev)
        if any(e[2] for e in ev): h2+=1; add('DIV',[Nn,L],src+' directed add-back'); add('MOD',[Nn,L],'UnsafeMath.sol:14 directed add-back')
json.dump({'seed':4141,'vectors':vecs,'events':events,'directed':{'mulmod':[hits,tries],'div':[h2,t2]}},open(sys.argv[1],'w'))
print(len(vecs),hits,tries,h2,t2); print(sorted(events.items()))
