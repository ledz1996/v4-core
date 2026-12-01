# Plant a fault in an in-memory copy of the researcher's lc.bits_of and see whether their check_update rejects.
import sys, os, json
W = os.path.abspath('../ethereum-reference.work')
sys.path.insert(0, os.path.join(W, 'scripts'))
import bls381, ssz, lc
suite = bls381.Suite(os.path.join(W, 'dl/rfc/rfc9380.txt'))
schedule = lc.fork_schedule('raw/mainnet.yaml')
def lower(x):
    if isinstance(x, dict): return {k: lower(v) for k, v in x.items()}
    if isinstance(x, list): return [lower(v) for v in x]
    return x.lower() if isinstance(x, str) else x
bs = lower(json.load(open('raw/bootstrap_chainsafe.json'))['data'])
GVR = '0x4b363db94e286120d76eb905340fdd4e54bfe9f06bf33ff6cf5ad27f511bfe95'
committee, period = lc.check_bootstrap(bs, '0x80a63bcef1ff940099eafd9a7c56df93537f5089091fd4a4ce50a565fdf4a6af')
orig = lc.bits_of
def bits_msb_first(h):
    b = ssz.hx(h)
    return [(b[i // 8] >> (7 - i % 8)) & 1 for i in range(512)]
res = []
for f in ['raw/fu_chainsafe.json', 'raw/fu_publicnode.json', 'raw/fu2_chainsafe.json']:
    u = lower(json.load(open(f))['data'])
    for name, fn in [('clean', orig), ('bits_msb_first', bits_msb_first)]:
        lc.bits_of = fn
        try:
            o = lc.check_update(u, committee, period, GVR, schedule, lambda p, m, s: bls381.fast_aggregate_verify(suite, p, m, s))
            r = {'file': f, 'variant': name, 'accepted': True, 'participants': o['participants']}
        except lc.Reject as e:
            r = {'file': f, 'variant': name, 'accepted': False, 'reject': str(e)}
        print(json.dumps(r), flush=True); res.append(r)
lc.bits_of = orig
json.dump(res, open('out/plant_fault.json', 'w'), indent=1)
