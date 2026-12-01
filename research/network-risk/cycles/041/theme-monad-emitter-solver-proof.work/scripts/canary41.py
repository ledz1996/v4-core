"""Cycle 41. Directed operands for the deployer's canary on Monad, for arms the stream proofs leave to the helpers.
Liquidity is the one of CANARY.md (111784961187105461123044393390, one position). For donate the script searches amounts
that make runtime::udiv (knuth_div with a two word divisor) take the estimate correction and the add back, and prints
the fee growth increment floor(amount * 2^128 / liquidity) by plain integers. For the swap it gives a price limit at
which the rounding add of block 0x5a34 carries out of the low limb.
usage: python3 -I canary41.py <out.json> <seed>"""
import sys, os, json, random, runpy
sys.argv, argv = [sys.argv[0]], sys.argv
g = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'helper_arms41.py'), run_name='lib')
sys.argv = argv
L0 = 111784961187105461123044393390
out = {'liquidity': str(L0), 'liquidityBits': L0.bit_length(), 'donate': {}, 'seed': int(argv[2])}
def arms(a, L):
    g['ARMS'].clear(); q = g['t_udiv']((a << 128) & g['M256'], L); assert q == ((a << 128) & g['M256']) // L
    return dict(g['ARMS']), q
for nm, a in (('CANARY.md donate(1,1) amount 1', 1), ('CANARY.md donate(0, 2^97)', 1 << 97)):
    ar, q = arms(a, L0); out['donate'][nm] = {'amount': str(a), 'arms': ar, 'feeGrowthIncrement': str(q)}
rnd = random.Random(int(argv[2])); want = {'DIV:add-back': None, 'DIV:estimate-corrected': None, 'DIV:top-limb-equal': None, 'DIV:zero-digit': None}
tries = 0
# amounts a deployer can pay with a test token: below 2^112
s = 64 - (L0 >> 64).bit_length(); vn1 = (L0 << s) >> 64 & g['M64']
while tries < 400000 and any(v is None for k, v in want.items() if k != 'DIV:top-limb-equal'):
    tries += 1
    a = rnd.getrandbits(rnd.choice([64, 80, 96, 100, 110]))
    if tries % 3 == 0:
        # numerator close below a multiple of the divisor: remainder windows with a top limb near the divisor's
        k = rnd.getrandbits(rnd.choice([40, 60, 100])); a = ((k * L0) >> 128) + rnd.choice([0, 1])
    if a == 0 or a >= 1 << 112: continue
    ar, q = arms(a, L0)
    for k in want:
        if want[k] is None and k in ar: want[k] = {'amount': str(a), 'amountBits': a.bit_length(), 'arms': ar, 'feeGrowthIncrement': str(q)}
out['donate']['directed'] = want; out['donate']['tries'] = tries
# a liquidity the deployer can choose for a pool of its own: normalised top limb 2^63 and the low limb as large as it
# can be, which is where the first quotient estimate is most often two too high and the add back runs
L1 = (1 << 96) + (1 << 33) - 1; w2 = {'DIV:add-back': None, 'DIV:top-limb-equal': None}; t2 = 0
while t2 < 400000 and any(v is None for v in w2.values()):
    t2 += 1
    a = rnd.getrandbits(rnd.choice([64, 80, 96, 100, 110]))
    if t2 % 3 == 0:
        k = rnd.getrandbits(rnd.choice([40, 60, 100])); a = ((k * L1) >> 128) + rnd.choice([0, 1])
    if t2 % 3 == 1: a = (rnd.getrandbits(40) << 64) | (g['M64'] - rnd.getrandbits(rnd.choice([1, 8, 32])))
    if a == 0 or a >= 1 << 112: continue
    ar, q = arms(a, L1)
    for k in w2:
        if w2[k] is None and k in ar: w2[k] = {'amount': str(a), 'amountBits': a.bit_length(), 'arms': ar, 'feeGrowthIncrement': str(q)}
out['donateOwnLiquidity'] = {'liquidity': str(L1), 'liquidityHex': hex(L1), 'directed': w2, 'tries': t2}
# swap: block 0x5a34, rounding add with a carry out of the low limb, on the narrow path
Lc = 1 << 80; P0 = 1 << 96; Dn = (1 << 80) - 1; P = Lc * Dn
amt = -(-P // (1 << 96)); fee = 3000; feeamt = -(-(amt * fee) // (1000000 - fee))
out['swapRoundingCarry'] = {'pool': 'hookless, fee 3000, tickSpacing 60, initialised at sqrtPriceX96 2^96 (tick 0), one position [-60, 60] of liquidity 2^80', 'liquidity': str(Lc), 'sqrtPriceBefore': str(P0), 'sqrtPriceLimitX96': str(P0 + Dn),
    'swap': 'zeroForOne false, amountSpecified -(2^70), sqrtPriceLimitX96 as given', 'floorQuotient': hex(P >> 96), 'remainderNonzero': P % (1 << 96) != 0,
    'amountIn': str(amt), 'feeAmount': str(feeamt), 'swapLogAmount1': str(-(amt + feeamt)), 'withACarryDroppedAmountInWouldBe': str((P >> 96) + 1 - (1 << 64))}
json.dump(out, open(argv[1], 'w'), indent=1); print(json.dumps(out, indent=1)[:3000])
