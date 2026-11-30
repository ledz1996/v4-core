"""The attacker calls on the deployed PoolManager of Monad by eth_call at the fixed block, with a state override that only
places the driver contract of tools/opdiff/pmdiff.py (it runs unlock, the calls, records each result and reverts, so nothing
is settled). Each returned word is compared with fresh40.py. Endpoints: rpc.monad.xyz, rpc-mainnet.monadinfra.com, rpc1.monad.xyz."""
import sys, os, json, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
import pmdiff as P
from rpc40 import R, EP, PM, W
import hx40 as H, fresh40 as F, cases40 as K
P.PM = PM; DRV = P.DRV; drv = P.driver()
BLOCK = K.PS['block']; M = (1 << 256) - 1; M128 = (1 << 128) - 1
def item(cd): return len(cd).to_bytes(2, 'big') + cd
def bd(d0, d1): return ((d0 & M128) << 128) | (d1 & M128)
def slot0(p): return p['price'] | ((p['tick'] & 0xffffff) << 160) | (p['fee'] << 208)
cases = []
kB = H.keyw(0, H.C1, 3000, 32767); iB = H.pid(0, H.C1, 3000, 32767)
for L in (K.L0, K.L0 - 1, K.L0 + 1):
    for amt in (-1000, -1, -999, -1001):
        calls = [H.c_init(kB, F.sqrt_at_tick(K.LO - 1)), H.c_mod(kB, K.LO, K.HI, L), H.c_swap(kB, False, amt, F.MAX_SQRT_PRICE - 1)] + [H.c_ext(H.pslot(iB, j)) for j in range(4)]
        pool = K.siteB_model(L); a0 = F.amount0_delta(K.PLO, K.PHI, L, True); d0, d1, _ = F.swap(pool, False, amt, F.MAX_SQRT_PRICE - 1, 32767)
        want = [None, bd(-a0, 0), bd(d0, d1), slot0(pool), pool['fg0'], pool['fg1'], pool['L']]
        cases.append(('siteB L0%+d amount %d' % (L - K.L0, amt), calls, want, {'wideStep': any(s['wideAmount1'] for s in pool['steps']), 'priceAfter': pool['price'], 'feeGrowth1After': pool['fg1']}))
for a0, a1 in ((1, 1), (1 << 64, 1), (0, 1), (1, 0)):
    calls = [H.c_donate(K.PK, a0, a1)] + [H.c_ext(K.PBASE + j) for j in range(4)]
    pool = K.pool_model(); d0, d1 = F.donate(pool, a0, a1)
    cases.append(('donate(%d, %d) pool 0x3783' % (a0, a1), calls, [bd(d0, d1), K.POOL_STORAGE[K.PBASE], pool['fg0'], pool['fg1'], pool['L']], {'feeGrowth0After': pool['fg0'], 'feeGrowth1After': pool['fg1'], 'feeGrowthDelta': [(pool['fg0'] - K.PS['fg0']) % (1 << 256), (pool['fg1'] - K.PS['fg1']) % (1 << 256)]}))
for zfo in (True, False):
    for amt in (1000, 1, 999, 1001):
        lim = F.MIN_SQRT_PRICE + 1 if zfo else F.MAX_SQRT_PRICE - 1
        calls = [H.c_swap(K.PK, zfo, amt, lim)] + [H.c_ext(K.PBASE + j) for j in range(4)]
        pool = K.pool_model(); d0, d1, _ = F.swap(pool, zfo, amt, lim, 1)
        cases.append(('exact output %d zeroForOne=%s pool 0x3783' % (amt, zfo), calls, [bd(d0, d1), slot0(pool), pool['fg0'], pool['fg1'], pool['L']], {'delta': [d0, d1], 'priceAfter': pool['price']}))
eps = ['official', 'monadinfra', 'rpc1']
out = {'block': BLOCK, 'driver': DRV, 'clientVersionBefore': {n: R(EP[n], 'web3_clientVersion', []) for n in eps}, 'cases': []}
hdr = {n: R(EP[n], 'eth_getBlockByNumber', [hex(BLOCK), False])['hash'] for n in eps}; out['blockHash'] = hdr
for name, calls, want, info in cases:
    data = b''.join(item(c) for c in calls) + b'\0\0'
    rec = {'name': name, 'calldataSha256': hashlib.sha256(data).hexdigest(), 'fresh': {k: (hex(v) if isinstance(v, int) else v) for k, v in info.items()}, 'answers': {}}
    for n in eps:
        try:
            r = R(EP[n], 'eth_call', [{'to': DRV, 'data': '0x' + data.hex(), 'gas': hex(25_000_000)}, hex(BLOCK), {DRV: {'code': '0x' + drv.hex()}}], tries=3)
            recs = P.parse(bytes.fromhex(r[2:]))
            words = [int.from_bytes(d[:32], 'big') if d else None for ok, d in recs]; oks = [ok for ok, d in recs]
            eq = all(oks) and len(words) == len(want) and all(wv is None or wv == g for wv, g in zip(want, words))
            rec['answers'][n] = {'sha256': hashlib.sha256(bytes.fromhex(r[2:])).hexdigest(), 'allOk': all(oks), 'equalsFresh': eq, 'words': [hex(x) if x is not None else None for x in words]}
        except Exception as e: rec['answers'][n] = {'err': str(e)[:200]}
    rec['endpointsAgree'] = len({a.get('sha256') for a in rec['answers'].values()}) == 1 and 'sha256' in list(rec['answers'].values())[0]
    rec['allEqualFresh'] = all(a.get('equalsFresh') for a in rec['answers'].values())
    out['cases'].append(rec); print(name, 'agree', rec['endpointsAgree'], 'fresh', rec['allEqualFresh'], {n: a.get('err', '')[:60] for n, a in rec['answers'].items() if 'err' in a})
out['clientVersionAfter'] = {n: R(EP[n], 'web3_clientVersion', []) for n in eps}
json.dump(out, open(os.path.join(W, 'out', 'rpccheck.json'), 'w'), indent=1)
print('cases', len(out['cases']), 'all endpoints agree', sum(c['endpointsAgree'] for c in out['cases']), 'all equal fresh', sum(c['allEqualFresh'] for c in out['cases']))
