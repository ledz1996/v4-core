#!/usr/bin/env python3
# Step 4 aid: the researcher's end-of-chain reference (fresh40.py, read from the verifier's copy) against the verifier's Go
# reference on seeded operands. usage: python3 -I xfresh.py <n> <seed>
import sys, os, json, random, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); V = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(V, 'rcopy', 'scripts'))
import fresh40 as F
n, seed = int(sys.argv[1]), int(sys.argv[2]); rnd = random.Random(seed)
U160 = (1 << 160) - 1
def price(): return rnd.choice([rnd.randrange(F.MIN_SQRT_PRICE, F.MAX_SQRT_PRICE), rnd.randrange(1, U160), F.sqrt_at_tick(rnd.randrange(-887272, 887273))])
def liq(): return rnd.choice([rnd.getrandbits(128), rnd.getrandbits(rnd.randrange(1, 129)), 111784961187105461123044393390 + rnd.randrange(-2, 3), (1 << 128) - 1, 1])
scs = []; theirs = []
def safe(f, *a):
    try: return f(*a)
    except Exception as e: return ('revert', type(e).__name__)
for i in range(n):
    k = i % 5
    if k == 0:
        t = rnd.randrange(-887272, 887273); scs.append({'op': 'sqrtPriceAtTick', 'tick': t}); theirs.append(str(F.sqrt_at_tick(t)))
    elif k == 1:
        p = rnd.randrange(F.MIN_SQRT_PRICE, F.MAX_SQRT_PRICE); scs.append({'op': 'tickAtSqrtPrice', 'sqrtPrice': str(p)}); theirs.append(F.tick_at_sqrt(p))
    elif k == 2:
        a, b, L, up = price(), price(), liq(), bool(rnd.getrandbits(1))
        scs.append({'op': 'amount1Delta', 'a': str(a), 'b': str(b), 'liquidity': str(L), 'zeroForOne': up}); theirs.append(str(F.amount1_delta(a, b, L, up)))
    elif k == 3:
        a, b, L, up = price(), price(), liq(), bool(rnd.getrandbits(1))
        scs.append({'op': 'amount0Delta', 'a': str(a), 'b': str(b), 'liquidity': str(L), 'zeroForOne': up}); theirs.append(safe(lambda: str(F.amount0_delta(a, b, L, up))))
    else:
        a, b, L = price(), price(), liq(); fee = rnd.choice([0, 100, 500, 3000, 9000, 999999, rnd.randrange(0, 1000000)])
        rem = rnd.choice([1, -1, 1000, -1000]) * rnd.getrandbits(rnd.choice([1, 10, 64, 100, 127, 160, 200, 254]))
        if rem == 0 or a == b: rem = -1000
        scs.append({'op': 'swapStep', 'a': str(a), 'b': str(b), 'liquidity': str(L), 'amountSpecified': str(rem), 'tick': fee})
        r = safe(F.swap_step, a, b, L, rem, fee); theirs.append(','.join(str(x) for x in r) if not (isinstance(r, tuple) and r and r[0] == 'revert') else r)
mine = json.loads(subprocess.run([os.path.join(V, 'out', 'goref')], input=json.dumps(scs).encode(), capture_output=True).stdout)
cnt = {}; bad = []
for s, t, m in zip(scs, theirs, mine):
    c = cnt.setdefault(s['op'], {'cases': 0, 'equal': 0, 'bothRevert': 0, 'wide': 0, 'different': 0})
    c['cases'] += 1; c['wide'] += 1 if m.get('wideMulDiv') else 0
    if 'revert' in m or (isinstance(t, tuple) and t[0] == 'revert'):
        if 'revert' in m and isinstance(t, tuple): c['bothRevert'] += 1
        else:
            c['different'] += 1
            if len(bad) < 5: bad.append((s, str(t), m))
        continue
    mv = m.get('sqrtPrice') or m.get('result') or m.get('tick')
    if s['op'] == 'tickAtSqrtPrice': mv = m['tick']
    if str(mv) == str(t): c['equal'] += 1
    else:
        c['different'] += 1
        if len(bad) < 5: bad.append((s, str(t), m))
out = {'seed': seed, 'cases': n, 'perFunction': cnt, 'examples': [str(b)[:600] for b in bad]}
json.dump(out, open(os.path.join(V, 'out', 'xfresh-s%d.json' % seed), 'w'), indent=1); print(json.dumps(out, indent=1)[:2500])
