"""The three attacker calls of cycle 39 at their nominal inputs through Monad's interpreter and Monad's native code (hxf),
with native block coverage (hxfcov), against fresh40.py."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hx40 as H, fresh40 as F
W = H.W
LO, HI = 26 * 32767, 27 * 32767
PLO, PHI = F.sqrt_at_tick(LO), F.sqrt_at_tick(HI)
L0 = -(-(1 << 256) // (PHI - PLO))
print('LO', LO, 'HI', HI, 'L0 log2', L0.bit_length(), L0, 'product>=2^256', L0 * (PHI - PLO) >= 1 << 256, (L0 - 1) * (PHI - PLO) >= 1 << 256)
def siteB(L, amt, fee=3000, ts=32767):
    k = H.keyw(0, H.C1, fee, ts); i = H.pid(0, H.C1, fee, ts)
    s = H.step(H.PM, H.c_init(k, F.sqrt_at_tick(LO - 1))) + H.step(H.PM, H.c_mod(k, LO, HI, L)) + H.close(0) + H.close(H.C1)
    s += H.step(H.PM, H.c_swap(k, False, amt, F.MAX_SQRT_PRICE - 1)) + H.close(H.C1) + H.close(0)
    for j in (0, 1, 2, 3): s += H.step(H.PM, H.c_ext(H.pslot(i, j)))
    return s
if __name__ == '__main__':
    out = H.run(H.world(), H.scen('siteB', siteB(L0, -1000)), 'nom', cov=os.path.join(W, 'out', 'cov-siteB.txt'), keep=True)
    r = H.parse(out)[0]; print(r['name'], r['same'])
    for l in r['native']: print(l[:260])
