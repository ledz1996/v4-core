# Is a modulus that takes the rare polarity at mod.go:283 a denominator SqrtPriceMath.sol:44 can form (d = (L<<96) + amount*sqrtP)?
# Pick an odd sqrtP p below 2^128, solve L = D * (2^96)^-1 mod p, amount = (D - L<<96)/p.
import sys
MINP=4295128739; M=(1<<256)-1
for D in [int(a,16) for a in sys.argv[1:]]:
    p=MINP|1
    while True:
        L=(D*pow(1<<96,-1,p))%p
        if L>0 and (D-(L<<96))>0: break
        p+=2
    amt=(D-(L<<96))//p; n1=L<<96
    assert n1+amt*p==D and amt*p<=M and L<(1<<128) and p>=MINP
    # mulDivRoundingUp(n1, p, D): require D > prod1
    prod=n1*p; assert D>(prod>>256)
    print(hex(D),'reachable: liquidity',L,'sqrtPriceX96',p,'amount',amt)
