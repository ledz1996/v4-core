import json,sys,re,os
TREE='/home/user/v4-core/src/..'
def parse(p):
    d={}; cur=None
    for l in open(p):
        l=l.strip()
        if l.startswith('SF:'):
            f=l[3:]; cur=d.setdefault(f,{'DA':{},'BR':{},'FN':{}}) if f.startswith('src/') and not f.startswith('src/test/') else None
        elif cur is None: continue
        elif l.startswith('DA:'):
            a,b=l[3:].split(',')[:2]; cur['DA'][int(a)]=cur['DA'].get(int(a),0)+int(b)
        elif l.startswith('BRDA:'):
            ln,blk,br,h=l[5:].split(','); k=(int(ln),int(blk),int(br)); h=0 if h=='-' else int(h)
            cur['BR'][k]=cur['BR'].get(k,0)+h
        elif l.startswith('FNDA:'):
            h,n=l[5:].split(',',1); cur['FN'][n]=cur['FN'].get(n,0)+int(h)
    return d
R='/home/user/v4-core/research/network-risk/cycles/047/coverage-map/results/'
MODES={'noiso':R+'lcov_noiso.info','iso':R+'lcov_iso.info'}
P={m:parse(p) for m,p in MODES.items()}
src={}
def text(f,ln):
    if f not in src: src[f]=open(os.path.join(TREE,f)).read().split('\n')
    L=src[f]; return L[ln-1].strip() if 0<ln<=len(L) else ''
out={'tool_draft_note_replaced':0,'tool':'forge 1.5.1 coverage; excluded test_fuzz_getTickAtSqrtPrice_getSqrtPriceAtTick_relation (fails). modes: noiso/iso = --ir-minimum default profile (assembly lines unmapped => all inline-assembly lines appear uncovered: artefact); debug_noiso/debug_iso = FOUNDRY_PROFILE=debug (no viaIR), same artefact for assembly? see notes','files':{}}

summ=[]
E0={'DA':{},'BR':{},'FN':{}}
for f in sorted(set().union(*[set(p) for p in P.values()])):
    a={m:P[m].get(f,E0) for m in MODES}
    ul={m:sorted(l for l,h in a[m]['DA'].items() if h==0) for m in MODES}
    ub={m:sorted(k for k,h in a[m]['BR'].items() if h==0) for m in MODES}
    e={'lines_total':{m:len(a[m]['DA']) for m in MODES},
       'branches_total':{m:len(a[m]['BR']) for m in MODES},
       'uncovered_lines':{m:[{'line':l,'text':text(f,l)} for l in ul[m]] for m in MODES},
       'uncovered_branches':{m:[{'line':k[0],'block':k[1],'branch':k[2],'text':text(f,k[0])} for k in ub[m]] for m in MODES},
       'uncovered_functions':{m:sorted(n for n,h in a[m]['FN'].items() if h==0) for m in MODES}}
    for x,y in (('noiso','iso'),):
        e['lines_covered_in_%s_only'%x]=[{'line':l,'text':text(f,l)} for l in sorted(set(ul[y])-set(ul[x]))]
        e['lines_covered_in_%s_only'%y]=[{'line':l,'text':text(f,l)} for l in sorted(set(ul[x])-set(ul[y]))]
        e['branches_covered_in_%s_only'%x]=[{'line':k[0],'block':k[1],'branch':k[2],'text':text(f,k[0])} for k in sorted(set(ub[y])-set(ub[x]))]
        e['branches_covered_in_%s_only'%y]=[{'line':k[0],'block':k[1],'branch':k[2],'text':text(f,k[0])} for k in sorted(set(ub[x])-set(ub[y]))]
    out['files'][f]=e
    summ.append((f,)+tuple(len(ul[m]) for m in MODES)+tuple(len(ub[m]) for m in MODES))
json.dump(out,open(R+'../coverage.json','w'),indent=1)
print('file L:noiso iso dbg dbgiso | B: ...')
for s_ in summ: print(*s_)
