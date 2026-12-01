import sys
p=sys.argv[1]; L=open(p).read().split('\n')
ins={158:'\tCnt[158][b]++; if Fault==158 && b==0 { b=1 } else if Fault==-158 && b==1 { b=0 }',
     274:'\tCnt[274][b]++; if Fault==274 && b==0 { b=1 }',275:'\tCnt[275][b]++; if Fault==275 && b==0 { b=1 }',276:'\tCnt[276][b]++; if Fault==276 && b==0 { b=1 }',277:'\tCnt[277][b]++; if Fault==277 && b==0 { b=1 }',
     278:'\tCnt[278][b]++; if Fault==278 { b^=1 }',
     283:'\tCnt[283][t]++',284:'\tCnt[284][t]++; if Fault==284 && t==1 { t=0 }',
     288:''}
out=[]
for i,l in enumerate(L,1):
    out.append(l)
    if i in ins and ins[i]: out.append(ins[i])
s='\n'.join(out)
s=s.replace('import (\n\t"math/bits"\n)','import (\n\t"math/bits"\n)\n\nvar Cnt = map[int]*[2]int{158:{},274:{},275:{},276:{},277:{},278:{},283:{},284:{}}\nvar Fault = 0\n',1)
open(p,'w').write(s)
