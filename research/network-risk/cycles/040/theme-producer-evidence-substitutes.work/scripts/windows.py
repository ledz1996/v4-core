"""H2: search fetched codes for byte windows cut from the PoolManager runtime.
Windows: 64 bytes (pc-32 .. pc+32) around pcs 22639 (site B), 10491 (donate) and 20672 (exact-output step), and for extra
information the fee copy (22513), the Position copy (22378), the general mulDiv head (22892) and the whole basic blocks
22544-22656 (site B), 10482-10519 (donate), 20607-20681 (exact output). The immutable at 13606-13637 lies in none of them.
Usage: windows.py <chainId> <pm address> <out.json>"""
import sys, os, json, hashlib
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cid, pm, outp = sys.argv[1], sys.argv[2].lower(), sys.argv[3]
rt = bytes.fromhex(json.load(open('/home/user/v4-core/research/network-risk/build/PoolManager.json'))['runtime'].replace('0x', ''))
assert len(rt) == 24009
WIN = {'siteB-64@22639': rt[22639 - 32:22639 + 32], 'donate-64@10491': rt[10491 - 32:10491 + 32], 'exactOut-64@20672': rt[20672 - 32:20672 + 32],
       'fee-64@22513': rt[22513 - 32:22513 + 32], 'position-64@22378': rt[22378 - 32:22378 + 32], 'mulDivHead-64@22892': rt[22892 - 32:22892 + 32],
       'siteB-block@22544-22656': rt[22544:22657], 'donate-block@10482-10519': rt[10482:10520], 'exactOut-block@20607-20681': rt[20607:20682],
       'siteB-tail-16@22624-22639': rt[22624:22640]}
d = os.path.join(W, 'raw', 'code-' + cid)
res = {k: [] for k in WIN}; n = 0; whole = []; hashes = {}
mask = lambda c: c[:13606] + b'\x00' * 32 + c[13638:] if len(c) >= 13638 else c
for f in sorted(os.listdir(d)):
    t = open(os.path.join(d, f)).read().strip()
    c = bytes.fromhex(t[2:] if t.startswith('0x') else t); n += 1
    ad = f[:-4]
    h = hashlib.sha256(c).hexdigest()[:16]; hashes.setdefault(h, []).append(ad)
    if len(c) == len(rt) and mask(c) == mask(rt): whole.append(ad)
    for k, w in WIN.items():
        i = c.find(w)
        if i >= 0: res[k].append([ad, i, len(c), h])
out = {'chainId': cid, 'codes': n, 'distinctCodeHashes': len(hashes), 'emptyCode': sum(1 for h, a in hashes.items() if h == hashlib.sha256(b'').hexdigest()[:16] for _ in a),
       'windowSha256': {k: hashlib.sha256(w).hexdigest() for k, w in WIN.items()}, 'wholeRuntimeModuloImmutable': whole,
       'hits': res, 'hitsOutsidePoolManager': {k: [x for x in v if x[0] != pm] for k, v in res.items()}}
json.dump(out, open(outp, 'w'), indent=1)
print('codes', n, 'distinct', len(hashes), 'whole runtime (immutable masked):', whole)
for k, v in res.items(): print(k, 'hits', len(v), 'outside PM', [x[:3] for x in v if x[0] != pm][:6])
