"""Agreement of swapmath2.step with tools/opdiff/v4math.compute_swap_step, and of the tick routes, on seeded inputs. Usage: xcheck_math.py <seed> <n>"""
import sys, random, json; sys.path.insert(0, 'scripts'); sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
import swapmath2 as S, v4math as V
seed, n = int(sys.argv[1]), int(sys.argv[2]); rnd = random.Random(seed); same = rev = diff = 0; bad = []
for i in range(n):
    t = rnd.randrange(-600000, 600000); cur = V.get_sqrt_price_at_tick(t) + rnd.randrange(0, 1 << rnd.randrange(1, 90))
    tt = t + rnd.choice([-1, 1]) * rnd.randrange(1, 400); target = V.get_sqrt_price_at_tick(tt)
    L = rnd.randrange(1, 1 << rnd.randrange(8, 128)); rem = rnd.choice([-1, 1]) * rnd.randrange(1, 1 << rnd.randrange(1, 127)); fee = rnd.choice([0, 100, 500, 3000, 10000, rnd.randrange(0, 10 ** 6)])
    try: a = S.step(cur, target, L, rem, fee)
    except S.Rev as e: a = "rev"
    try: b = V.compute_swap_step(cur, target, L, rem, fee)
    except V.Revert as e: b = "rev"
    if a == "rev" and b == "rev": rev += 1
    elif a != "rev" and b != "rev" and tuple(a) == tuple(b): same += 1
    else:
        diff += 1; bad.append([cur, target, L, rem, fee, str(a), str(b)])
tk = 0; tkbad = 0
for i in range(2000):
    t = rnd.randrange(-880000, 880000); p = V.get_sqrt_price_at_tick(t) + rnd.randrange(1, 1 << 40)
    if p >= V.get_sqrt_price_at_tick(t + 1): continue
    tk += 1; tkbad += (S.tick_of_price_real(p)[0] != V.get_tick_at_sqrt_price(p))
print(json.dumps({"seed": seed, "n": n, "same": same, "bothRevert": rev, "differ": diff, "examples": bad[:3], "tickCases": tk, "tickDiffer": tkbad}))
