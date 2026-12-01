# Reads the Go handler sources saved by engine-map (untrusted data, read only; run with python3 -I)
import re, sys, hashlib, json, os
SRC = sys.argv[1]
forks = ['nitro-geth-fork@0e446032d5b5','bor-v2.13.0-beta2@6976194f9eef','bsc-v1.8.2@54afaff4da31','celo-op-geth-celo-rebase-19@c69d62ac387b','libevm-avalanche@d398bc4dbe41']
ops = ['opAdd','opSub','opMul','opDiv','opSdiv','opMod','opSmod','opExp','opSignExtend','opNot','opLt','opGt','opSlt','opSgt','opEq','opIszero','opAnd','opOr','opXor','opByte','opAddmod','opMulmod','opSHL','opSHR','opSAR']
def body(txt, name):
    m = re.search(r'^func %s\(.*?\n\}\n' % name, txt, re.S|re.M)
    if not m: return None
    b = m.group(0)
    line = txt[:m.start()].count('\n')+1
    return line, b
out = {}
for f in forks:
    txt = open(os.path.join(SRC, f, 'core/vm/instructions.go')).read()
    for o in ops:
        r = body(txt, o)
        if r is None:
            out.setdefault(o, {})[f] = None; continue
        line, b = r
        # normalise: drop signature line, whitespace
        inner = '\n'.join(l.strip() for l in b.split('\n')[1:] if l.strip() and not l.strip().startswith('//'))
        out.setdefault(o, {})[f] = (line, hashlib.sha256(inner.encode()).hexdigest()[:12], b)
res = {}
for o in ops:
    hs = {f:(v[1] if v else None) for f,v in out[o].items()}
    groups = {}
    for f,h in hs.items(): groups.setdefault(h, []).append(f)
    res[o] = {'lines': {f:(v[0] if v else None) for f,v in out[o].items()}, 'groups': groups}
    print(o, 'distinct bodies:', len(groups), {h:[x.split('@')[0] for x in fs] for h,fs in groups.items()})
    if len(groups) > 1:
        for h, fs in groups.items():
            print('   ---', fs[0]); print(out[o][fs[0]][2])
json.dump(res, open(sys.argv[2], 'w'), indent=1)
