import json,random,sys
rng=random.Random(4143); M=(1<<256)-1; MINP=4295128739; MAXP=1461446703485210103287273052203988822378723970342
out=[]
def add(m,cat,xs=None):
    if (1<<192)<=m<=M: out.append({'m':hex(m),'cat':cat,'xy':xs or []})
add(M,'src FullMath.sol:24',[[hex(rng.randrange(1,1<<256)),hex(rng.randrange(1,1<<256))] for _ in range(64)])
V=json.load(open(sys.argv[1]))['vectors']
seen=set()
for v in V:
    if v['op']=='MULMOD':
        a,b,m=[int(x,16) for x in v['args']]
        if m>=(1<<192) and m!=M and m not in seen: seen.add(m); add(m,'src vectors.json '+v['src'],[[hex(a),hex(b)]])
for i in range(40000):
    L=rng.randrange(1,1<<128); p=rng.randrange(MINP,MAXP) if rng.random()<.5 else rng.randrange(MINP,1<<rng.randrange(33,161)); n1=L<<96
    amt=rng.randrange(1,1<<rng.randrange(1,256)); pr=amt*p
    if rng.random()<.5:
        if pr<=M and n1+pr<=M: add(n1+pr,'src SqrtPriceMath.sol:47',[[hex(n1),hex(p)]])
    elif n1>pr: add(n1-pr,'src SqrtPriceMath.sol:71',[[hex(n1),hex(p)]])
LV=[0,1,2,1<<32,(1<<63),(1<<63)-1,(1<<63)+1,(1<<64)-1,(1<<64)-2]
for t in [1,2,3,(1<<63),(1<<63)+1,(1<<64)-1,(1<<64)-2,(1<<32)+1]:
    for l2 in LV:
        for l1 in LV:
            for l0 in LV:
                for s in (0,1,31,62,63):
                    m=((t<<192)|(l2<<128)|(l1<<64)|l0)>>s if s else ((t<<192)|(l2<<128)|(l1<<64)|l0)
                    add(m,'structured')
for k in range(256):
    for m in [(1<<255)+(1<<k),M-(1<<k)+1,M-(1<<k),(1<<255)-(1<<k) if k<255 else 0,(1<<k)*((1<<(256-k))-1) if k>0 else 0]: add(m,'structured')
for i in range(100000): add(rng.randrange(1<<192,1<<256) >> rng.randrange(0,64),'random')
json.dump(out,open(sys.argv[2],'w')); print(len(out))
