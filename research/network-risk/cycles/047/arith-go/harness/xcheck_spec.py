# Cross-check: high-level spec (srcspec.py, from src/ text) vs probe bytecode on exact integers (mini-EVM).
import sys, random, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe, evm, srcspec as S
rnd = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 4701)
N = int(sys.argv[2]) if len(sys.argv) > 2 else 300
ex = evm.ExactOps()
def bits(k): return rnd.getrandbits(rnd.randint(1, k))
def price(): return rnd.choice([rnd.randint(S.MIN_SQRT_PRICE, S.MAX_SQRT_PRICE), S.getSqrtPriceAtTick(rnd.randint(-887272, 887272)), (1<<96)+rnd.getrandbits(40), bits(160)])
def sint(k):
    v = rnd.getrandbits(rnd.randint(1, k - 1)); return -v if rnd.random() < 0.5 else v
GEN = {
 'mulDiv': lambda: [bits(256), bits(256), bits(256)], 'mulDivRoundingUp': lambda: [bits(256), bits(256), bits(256)],
 'divRoundingUp': lambda: [bits(256), bits(256)], 'simpleMulDiv': lambda: [bits(256), bits(256), bits(256)],
 'getAmount0Delta': lambda: [price(), price(), bits(128), rnd.random() < .5], 'getAmount1Delta': lambda: [price(), price(), bits(128), rnd.random() < .5],
 'getAmount0DeltaSigned': lambda: [price(), price(), sint(128)], 'getAmount1DeltaSigned': lambda: [price(), price(), sint(128)],
 'getNextSqrtPriceFromAmount0RoundingUp': lambda: [price(), bits(128), bits(256), rnd.random() < .5],
 'getNextSqrtPriceFromAmount1RoundingDown': lambda: [price(), bits(128), bits(256), rnd.random() < .5],
 'getNextSqrtPriceFromInput': lambda: [price(), bits(128), bits(200), rnd.random() < .5],
 'getNextSqrtPriceFromOutput': lambda: [price(), bits(128), bits(160), rnd.random() < .5],
 'computeSwapStep': lambda: [price(), price(), bits(128), sint(256), rnd.choice([0, 1, 100, 500, 3000, 10000, 999999, 1000000, rnd.randint(0, 10**6)])],
 'getSqrtPriceAtTick': lambda: [rnd.choice([rnd.randint(-887272, 887272), rnd.randint(-(1 << 23), (1 << 23) - 1)])],
 'getTickAtSqrtPrice': lambda: [rnd.choice([rnd.randint(S.MIN_SQRT_PRICE, S.MAX_SQRT_PRICE - 1), S.getSqrtPriceAtTick(rnd.randint(-887272, 887271)) + rnd.choice([-1, 0, 1]), bits(160)])],
 'compress': lambda: [rnd.randint(-(1 << 23), (1 << 23) - 1), rnd.randint(1, 32767)], 'position': lambda: [rnd.randint(-(1 << 23), (1 << 23) - 1)],
 'tickSpacingToMaxLiquidityPerTick': lambda: [rnd.randint(1, 32767)],
 'mostSignificantBit': lambda: [bits(256)], 'leastSignificantBit': lambda: [bits(256) << rnd.randint(0, 255) & S.M256],
 'addDelta': lambda: [bits(128), sint(128)], 'absDiff': lambda: [bits(160), bits(160)],
 'balanceDeltaAdd': lambda: [sint(256), sint(256)], 'balanceDeltaSub': lambda: [sint(256), sint(256)], 'toBalanceDeltaRaw': lambda: [sint(128), sint(128)],
 'balanceDeltaAmount0': lambda: [sint(256)], 'balanceDeltaAmount1': lambda: [sint(256)], 'slot0Tick': lambda: [bits(256)],
 'maxUsableTick': lambda: [rnd.randint(1, 32767)], 'minUsableTick': lambda: [rnd.randint(1, 32767)],
}
tot = bad = 0; rev = 0
for name, g in GEN.items():
    for i in range(N):
        a = g()
        if name in ('getTickAtSqrtPrice',) and a[0] < 0: continue
        k, d = probe.model(name, a, ex)
        w = S.spec(name, a)
        got = (k, probe.decode(name, d)) if k == 'return' else (k, d)
        tot += 1; rev += k == 'revert'
        if got != w:
            bad += 1
            if bad <= 15: print('MISMATCH', name, a, 'bytecode', got, 'spec', w)
print(json.dumps({'cases': tot, 'reverting': rev, 'mismatch': bad}))
