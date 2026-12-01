# Extract EVM / integer-library package versions and sources from Cargo.lock and go.mod files in raw/locks.
import os,re,json,sys
O='/home/user/v4-core/research/network-risk/cycles/047/engine-map/raw/locks/'
WANT=re.compile(r'^(revm|revm-interpreter|revm-context|revm-handler|revm-context-interface|op-revm|ruint|alloy-primitives|evm2|evm2-\w+|alloy-evm|alloy-op-evm|mega-evm|celo-revm|reth-evm|tempo-revm|tempo-evm|arc-evm\w*|revmc\w*|intx)$')
res={}
for fn in sorted(os.listdir(O)):
    p=O+fn; t=open(p).read(); r={}
    if fn.endswith('.lock'):
        for blk in t.split('[[package]]')[1:]:
            n=re.search(r'name = "([^"]+)"',blk).group(1); v=re.search(r'version = "([^"]+)"',blk).group(1)
            s=re.search(r'source = "([^"]+)"',blk); s=s.group(1) if s else 'workspace'
            if WANT.match(n) or n.startswith(('evm2','tempo-revm','arc-')) and ('evm' in n):
                s2=re.sub(r'\?.*#','#',s) if 'git+' in s else s.replace('registry+https://github.com/rust-lang/crates.io-index','crates.io')
                r.setdefault(n,[]).append(v+' '+s2[:110])
    elif fn.endswith('.go.mod'):
        for l in t.split('\n'):
            if re.search(r'holiman/uint256|ethereum/go-ethereum|ava-labs/libevm|ava-labs/coreth|OffchainLabs/go-ethereum|0xPolygon/bor|celo-org',l): r.setdefault('lines',[]).append(l.strip())
    res[fn]=r
json.dump(res,open('/home/user/v4-core/research/network-risk/cycles/047/engine-map/results/lock_versions.json','w'),indent=1)
for fn,r in res.items():
    print('##',fn)
    for k,v in r.items(): print('  ',k,'|',' ; '.join(v)[:400])
