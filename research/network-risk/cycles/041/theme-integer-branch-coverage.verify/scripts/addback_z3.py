# Own z3 model of holiman/uint256 v1.3.2 udivremKnuth one step (uint256.go:481-511, addTo :443, subMulTo :454)
# Claims checked: (a) when add-back runs, addTo carry out of limb n-1 is 1; (b) after the step the n limb remainder < d and
# quotient digit is exact. Limb width W is a parameter; the algorithm text is width generic.
import sys, z3, time
def run(n, W, fault=None):
    B=z3.BitVecVal
    u=[z3.BitVec('u%d'%i,W) for i in range(n+1)]
    d=[z3.BitVec('d%d'%i,W) for i in range(n)]
    X=W*(n+3)
    val=lambda ls: sum((z3.ZeroExt(X-W,l)<<(W*i)) for i,l in enumerate(ls))
    s=z3.Solver()
    dh,dl=d[n-1],d[n-2]
    s.add(z3.Extract(W-1,W-1,dh)==1)              # normalised
    s.add(z3.ULT(val(u[1:]),val(d)))              # invariant: top n limbs of window < d
    u2,u1,u0=u[n],u[n-1],u[n-2]
    M=B(2**W-1,W)
    num=z3.Concat(u2,u1); den=z3.ZeroExt(W,dh)
    q0=z3.Extract(W-1,0,z3.UDiv(num,den)); r0=z3.Extract(W-1,0,z3.URem(num,den))
    p=z3.ZeroExt(W,q0)*z3.ZeroExt(W,dl); ph=z3.Extract(2*W-1,W,p); pl=z3.Extract(W-1,0,p)
    q1=z3.If(z3.Or(z3.UGT(ph,r0),z3.And(ph==r0,z3.UGT(pl,u0))),q0-1,q0)
    qhat=z3.If(z3.UGE(u2,dh),M,q1)
    if fault=='noDlTest': qhat=z3.If(z3.UGE(u2,dh),M,q0)
    borrow=B(0,W); x=list(u)
    for i in range(n):
        s_=x[i]-borrow; c1=z3.If(z3.ULT(x[i],borrow),B(1,W),B(0,W))
        pp=z3.ZeroExt(W,d[i])*z3.ZeroExt(W,qhat); phi=z3.Extract(2*W-1,W,pp); plo=z3.Extract(W-1,0,pp)
        t=s_-plo; c2=z3.If(z3.ULT(s_,plo),B(1,W),B(0,W))
        x[i]=t; borrow=phi+c1+c2
    top=u2-borrow
    addback=z3.ULT(u2,borrow)
    carry=B(0,W); y=list(x)
    for i in range(n):
        sm=z3.ZeroExt(1,y[i])+z3.ZeroExt(1,d[i])+z3.ZeroExt(1,carry)
        y[i]=z3.Extract(W-1,0,sm); carry=z3.ZeroExt(W-1,z3.Extract(W,W,sm))
    if fault=='carryForced0': carry=B(0,W)
    top2=top+carry
    qf=z3.If(addback,qhat-1,qhat)
    rem=z3.If(addback,val(y[:n]),val(x[:n]))
    topf=z3.If(addback,top2,top)
    Wv=val(u); dv=val(d)
    correct=z3.And(topf==0, z3.ULT(rem,dv), Wv==z3.ZeroExt(X-W,qf)*dv+rem)
    res={}
    for name,goal in [('carry0_on_addback',z3.And(addback,carry==0)),('step_wrong',z3.Not(correct)),('addback_reachable',addback)]:
        s.push(); s.add(goal); t=time.time(); r=s.check(); res[name]=(str(r),round(time.time()-t,1)); s.pop()
    return res
for n,W in [(int(a.split(':')[0]),int(a.split(':')[1])) for a in sys.argv[1].split(',')]:
    print(n,W,run(n,W), 'fault noDlTest:',run(n,W,'noDlTest')['step_wrong'] if len(sys.argv)>2 else '', 'fault carry0:',run(n,W,'carryForced0')['step_wrong'] if len(sys.argv)>2 else '',flush=True)
