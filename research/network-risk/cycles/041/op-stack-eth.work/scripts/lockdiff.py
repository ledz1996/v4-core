import sys,re
def load(p):
    t=open(p).read(); d={}
    for blk in t.split('[[package]]')[1:]:
        n=re.search(r'name = "([^"]+)"',blk).group(1); v=re.search(r'version = "([^"]+)"',blk).group(1)
        c=re.search(r'checksum = "([^"]+)"',blk); s=re.search(r'source = "([^"]+)"',blk)
        d.setdefault(n,set()).add((v,(c.group(1) if c else (s.group(1) if s else 'path'))))
    return d
a,b=load(sys.argv[1]),load(sys.argv[2]); pat=re.compile(sys.argv[3])
for n in sorted(set(a)|set(b)):
    if not pat.search(n): continue
    x,y=a.get(n,set()),b.get(n,set())
    print(('SAME ' if x==y else 'DIFF '),n,sorted(v for v,_ in x),sorted(v for v,_ in y))
