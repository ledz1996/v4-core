"""helper used once to choose swap amounts so that each swap ends where the scenario wants it (bisection on the
exact-integer model). usage: python3 -I tune.py <op index> <target tick>"""
import sys, os, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario as S
from spec_pool import Revert
idx, target = int(sys.argv[1]), int(sys.argv[2])
o = S.ops()
m = S.Model()
m.run(o[:idx])
op = o[idx]
_, p, zfo, amt, lim = op
sign = -1 if amt < 0 else 1


def tick_after(a):
    mm = copy.deepcopy(m)
    P = mm.pools[p]
    try:
        P.swap(zfo == 1, sign * a, lim)
    except Revert:
        return None
    return P.tick


lo, hi = 1, 1 << 126
while hi - lo > max(1, lo // 10 ** 9):
    mid = (lo + hi) // 2
    t = tick_after(mid)
    moving_down = zfo == 1
    if t is not None and ((t > target) if moving_down else (t < target)):
        lo = mid
    else:
        hi = mid
print(op, "->", lo, tick_after(lo), "start tick", m.pools[p].tick)
