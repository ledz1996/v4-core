# z3 bit-vector model of one iteration of udivremKnuth (uint256.go:481-518 of v1.3.2, same text in v1.2.4)
# on normalised limbs. W = limb width (64 for operand generation, smaller for exhaustive-style proofs).
#   form='div' : qhat0, rhat defined with UDiv/URem (used for the small-width proofs)
#   form='mul' : qhat0, rhat free with u2:u1 == qhat0*dh + rhat, rhat < dh (same relation, far easier to solve at W=64)
from z3 import *


def step(n, W=64, addback=True, qdec=True, form='mul', pfx=''):
    """n = len(d). u[0..n] is the window (u[n] most significant), d[0..n-1] the normalised divisor."""
    d = [BitVec('%sd%d' % (pfx, i), W) for i in range(n)]
    u = [BitVec('%su%d' % (pfx, i), W) for i in range(n + 1)]
    dh, dl = d[n - 1], d[n - 2]
    u2, u1, u0 = u[n], u[n - 1], u[n - 2]
    D = Concat(*reversed(d))
    U = Concat(*reversed(u))
    pre = [Extract(W - 1, W - 1, dh) == 1,                    # normalised
           ULT(Concat(*reversed(u[1:])), D)]                  # top n limbs of the window < d (loop invariant)
    overflow = UGE(u2, dh)
    num = Concat(u2, u1)
    if form == 'div':
        qhat0 = Extract(W - 1, 0, UDiv(num, ZeroExt(W, dh)))
        rhat = Extract(W - 1, 0, URem(num, ZeroExt(W, dh)))
    else:
        qhat0 = BitVec(pfx + 'qhat0', W)
        rhat = BitVec(pfx + 'rhat', W)
        # only meaningful when there is no overflow (u2 < dh)
        pre.append(Implies(Not(overflow), And(num == ZeroExt(W, qhat0) * ZeroExt(W, dh) + ZeroExt(W, rhat), ULT(rhat, dh))))
    corr = And(Not(overflow), UGT(ZeroExt(W, qhat0) * ZeroExt(W, dl), Concat(rhat, u0)))
    q1 = If(corr, qhat0 - 1, qhat0) if qdec else qhat0
    qc = If(overflow, BitVecVal(-1, W), q1)
    Dw = ZeroExt(W, D)
    prod = ZeroExt(n * W, qc) * Dw
    need_back = UGT(prod, U)                                  # subMulTo borrow exceeds u2  <=>  qc*d > window
    qf = If(need_back, qc - 1, qc) if addback else qc
    rem = U - ZeroExt(n * W, qf) * Dw                         # wraps like the limb code when the add-back is missing
    out = dict(d=d, u=u, pre=And(*pre), overflow=overflow, corr=corr, need_back=need_back, qhat0=qhat0, rhat=rhat,
               qc=qc, qf=qf, rem=rem, D=D, U=U, W=W, n=n)
    if form == 'div':
        out['q_true'] = Extract(W - 1, 0, UDiv(U, Dw))
        out['r_true'] = URem(U, Dw)
    return out


def val(model, x):
    return model.eval(x, model_completion=True).as_long()
