import z3
for n in (2,3,4):
    N=64*n; X=N+2
    r,d=z3.BitVecs('r d',X)
    s=z3.Solver(); s.add(z3.ULT(d,z3.BitVecVal(1,X)<<N), z3.UGT(d,0), z3.ULT(r,d))
    low=(r-d)&((z3.BitVecVal(1,X)<<N)-1)   # low n limbs after the over-subtraction
    s.add(z3.ULT(low+d, z3.BitVecVal(1,X)<<N))  # carry 0
    print(n,'carry0 possible?',s.check())
# overflow arm bound: u2>=dh, window W < d*b, d normalised  => floor(W/d) >= b-2 (so qhat=b-1 <= q+1)
for n in (2,3,4):
    N=64*n; X=N+70
    W,d=z3.BitVecs('W d',X); b=z3.BitVecVal(1,X)<<64
    s=z3.Solver(); s.add(z3.ULT(d,z3.BitVecVal(1,X)<<N), z3.UGE(d,z3.BitVecVal(1,X)<<(N-1)), z3.ULT(W,d*b))
    s.add(z3.UGE(z3.LShR(W,N), z3.LShR(d,N-64)))
    s.add(z3.ULT(z3.UDiv(W,d), b-2))
    print(n,'overflow arm with q < b-2 possible?',s.check())
