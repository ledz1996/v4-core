"""Source-shaped operands built by algebra to reach the rare steps of long division: a quotient digit estimated one
too large (add-back) at the top digit and at lower digits, a digit that overflows the two-by-one estimate, and exact
multiples of the modulus. The idea in every family: make the 512 bit product X equal to c*v - E, where v is the
modulus, c = (t+1) * 2^(64k) and E is too small to change the three limbs the estimate reads. Then the digit at
position k is t but the estimate says t+1.
  D1  Position.sol:94-96 -> FullMath.sol:24: mulmod(g, L, 2^256-1) with g = 2^256-1-e (a fee growth difference that
      wrapped by e+1) and L = (t+1)*2^(64k) + s. X = L*(2^256-1) - L*e.
  D2  SwapMath.sol:65 and :74: mulDiv(x, c, 10^6) with x*c = (t+1)*(2^256-1) - eps, eps = ((t+1)*(2^256-1)) mod c,
      which includes products that are exact multiples of 2^256-1 (the word must be 0, not 2^256-1).
  D3  SqrtPriceMath.sol:208-209: mulDiv(L<<96, PB-PA, PB) with L = (t+1)*2^32 or (t+1)*2^96 and a small PA, so that
      X = (t+1)*2^(64k)*PB - (t+1)*2^(64k)*PA.
  D4  SqrtPriceMath.sol:42-47: mulDivRoundingUp(L<<96, P, m) with m = L<<96 + amount*P four limbs wide and
      L*2^96*P = (t+1)*2^128*m - E: choose P > c = (t+1)*2^128 and amount, then E = (c*amount*P) mod (2^96*(P-c)) and
      L = (c*amount*P - E) / (2^96*(P-c)).
  D5  SqrtPriceMath.sol:96 and :104: (amount<<96)/L with amount = (t+1)*2^32*L - e for a two limb L.
usage: gen_directed.py <seed> <per family> <out.txt>"""
import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shapes
M = shapes.M; MIN_P, MAX_P = shapes.MIN_P, shapes.MAX_P; B = 1 << 64
seed, per, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
rnd = random.Random(seed); lines = []
def emit(ops, note):
    for op, a, b, c, src in ops: lines.append(f'{op} {a:x} {b:x} {c:x} # {src} {note}')
SM = [0, 1, 2, 3, (1 << 31), (1 << 32) - 1, 1 << 32, (1 << 63) - 1, 1 << 63, (1 << 63) + 1, B - 3, B - 2, B - 1]
def small(bits=64):
    r = rnd.random()
    v = rnd.choice(SM) if r < 0.6 else (rnd.getrandbits(rnd.randrange(1, bits + 1)) if r < 0.85 else rnd.getrandbits(bits))
    return v & ((1 << bits) - 1)
# D1
for _ in range(per):
    e = small(64) if rnd.random() < 0.8 else small(128); k = rnd.choice((0, 0, 1)); t1 = max(1, small(64)); s = small(64) if k else 0
    L = (t1 << (64 * k)) + s
    if not 1 <= L < (1 << 128): continue
    emit(shapes.F(M - e, L), f'D1 g=2^256-1-{e:#x} L={L:#x}')
# D2
for _ in range(per):
    fee = rnd.choice((0, 1, 100, 500, 3000, 10000, 999999, rnd.randrange(0, 10 ** 6)))
    for c, kind in ((10 ** 6 - fee, 65), (fee, 74)):
        if c < 2: continue
        t1 = rnd.randrange(1, max(2, c // 2)); eps = (t1 * M) % c; x = (t1 * M - eps) // c
        for dx in (0, 1, -1):
            xx = x + dx
            if not 0 < xx < (1 << 255): continue
            ops = shapes.muldiv(xx, c, 10 ** 6, False, 'SwapMath.sol:65')[0] if kind == 65 else (shapes.muldiv(xx, c, 10 ** 6 - c, True, 'SwapMath.sol:74 and :104')[0] if c < 10 ** 6 else [])
            emit(ops, f'D2 x*c=(t+1)*(2^256-1)-eps{dx:+d}*c t+1={t1} c={c}')
# D3
for _ in range(per):
    t1 = max(1, small(31)); sh = rnd.choice((32, 96)); L = t1 << sh
    PA = MIN_P + small(20) if rnd.random() < 0.7 else min(MAX_P - 2, max(MIN_P, small(62) // t1))
    PB = min(MAX_P - 1, max(1 << 128, shapes.word(rnd, 160)))
    if not (1 <= L < (1 << 128) and MIN_P <= PA < PB): continue
    for up in (True, False): emit(shapes.C(L, PA, PB, up), f'D3 L={L:#x} PA={PA:#x} PB={PB:#x}')
# D4
n4 = 0
for _ in range(per * 4):
    t1 = max(1, small(30)); c = t1 << 128
    P = rnd.randrange(c + 1, MAX_P) if rnd.random() < 0.5 else min(MAX_P - 1, c + 1 + shapes.word(rnd, 159))
    if not c < P < MAX_P: continue
    amount = rnd.getrandbits(rnd.randrange(60, 96)) | 1
    den = (1 << 96) * (P - c); num = c * amount * P; E = num % den; L = (num - E) // den
    if not 1 <= L < (1 << 128): continue
    m = (L << 96) + amount * P
    if m >> 256 or m >> 192 == 0: continue
    emit(shapes.A1(L, P, amount), f'D4 L={L:#x} P={P:#x} amount={amount:#x} t+1={t1}'); n4 += 1
    if n4 >= per: break
# D5
for _ in range(per):
    L = max(B, shapes.word(rnd, 128)); t1 = max(1, small(20)); e = max(1, small(32))
    amount = (t1 << 32) * L - e
    if not 0 < amount < (1 << 160): continue
    emit(shapes.B(L, amount, True) + shapes.B(L, amount, False), f'D5 amount=(t+1)*2^32*L-e L={L:#x} t+1={t1} e={e}')
open(out, 'w').write('\n'.join(lines) + '\n'); print(len(lines), 'tuples, seed', seed)
