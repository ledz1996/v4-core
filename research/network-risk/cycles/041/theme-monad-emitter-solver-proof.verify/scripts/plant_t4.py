"""Step 3: plant a fault of the verifier's choosing in an in-memory copy of the 0x5860 stream and run the
researcher's T4 (chain41.t4_wide) unchanged. Usage: plant_t4.py <work dir> <out.json> <timeout s>"""
import sys, os, json
W = sys.argv[1]; sys.path.insert(0, os.path.join(W, 'scripts'))
import chain41
D = json.load(open(os.path.join(W, 'out/model/dump-h1.json')))
fault = {'0x5860': [('shr rdi,0x20', 'sar rdi,0x20', None)]}
assert sum(l == 'shr rdi,0x20' for l in D['0x5860']['stream']) == 1
r = chain41.t4_wide(D, float(sys.argv[3]), fault)
json.dump({'fault': 'shr rdi,0x20 -> sar rdi,0x20 in 0x5860', 'T4': r}, open(sys.argv[2], 'w'), indent=1, default=str)
print('verdict', r['verdict'], 'faultHits', r['faultHits'])
for p in r['paths']:
    if p['result'] != 'unsat': print(' caught on', p['blocks'], p.get('failed'), p.get('witness'))
