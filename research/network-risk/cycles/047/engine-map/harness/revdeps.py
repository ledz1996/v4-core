# Reverse-dependency chains in a Cargo.lock: who pulls a target package (name or name@version) into the graph.
import re,sys
lock,target=sys.argv[1],sys.argv[2]
t=open(lock).read(); pk={}; deps={}
for blk in t.split('[[package]]')[1:]:
    n=re.search(r'name = "([^"]+)"',blk).group(1); v=re.search(r'version = "([^"]+)"',blk).group(1)
    d=re.search(r'dependencies = \[(.*?)\]',blk,re.S); ds=re.findall(r'"([^"]+)"',d.group(1)) if d else []
    key=n+'@'+v; deps[key]=[]
    for x in ds:
        p=x.split(' '); deps[key].append(p[0]+('@'+p[1] if len(p)>1 else ''))
names={}
for k in deps: names.setdefault(k.split('@')[0],[]).append(k)
def res(x): return [x] if '@' in x and x in deps else names.get(x.split('@')[0],[]) if '@' not in x else [x]
rev={}
for k,ds in deps.items():
    for x in ds:
        for y in res(x): rev.setdefault(y,set()).add(k)
tg=[k for k in deps if k==target or k.split('@')[0]==target]
for T in tg:
    # BFS upward, print up to 6 chains to roots
    from collections import deque
    q=deque([[T]]); seen={T}; roots=[]
    while q and len(roots)<6:
        path=q.popleft(); up=rev.get(path[-1],set())
        if not up: roots.append(path); continue
        for u in sorted(up):
            if u not in seen: seen.add(u); q.append(path+[u])
    print(T,'direct dependents:',sorted(rev.get(T,set()))[:15])
    for r in roots: print('   chain:',' <- '.join(r))
