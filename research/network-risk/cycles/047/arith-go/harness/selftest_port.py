# Port self-test: the uint256 port (both versions, three handler styles) against exact integers
# on random, sparse and edge operands. Seed fixed. Any disagreement is either a port mistake or a
# defect in the published source and is printed in full.
import random, sys, json
import u256go as G, evm
rnd = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 47047)
N = int(sys.argv[2]) if len(sys.argv) > 2 else 20000
M256 = evm.M256
EDGE = [0, 1, 2, 3, 0xff, 1 << 63, (1 << 64) - 1, 1 << 64, (1 << 64) + 1, (1 << 96), (1 << 127), (1 << 128) - 1, 1 << 128,
        (1 << 160) - 1, 1 << 191, (1 << 192) - 1, 1 << 192, (1 << 192) + 1, (1 << 255) - 1, 1 << 255, (1 << 255) + 1, M256 - 1, M256,
        10**6, 4295128739, 1461446703485210103287273052203988822378723970342]
def rv():
    k = rnd.random()
    if k < 0.15: return rnd.choice(EDGE)
    if k < 0.45: return rnd.getrandbits(rnd.choice([8, 24, 63, 64, 65, 96, 127, 128, 129, 160, 191, 192, 193, 224, 255, 256]))
    if k < 0.6:  # sparse limbs
        return sum(rnd.choice([0, 1, (1 << 63), (1 << 64) - 1, rnd.getrandbits(64)]) << (64 * i) for i in range(4))
    if k < 0.7: return (M256 - rnd.getrandbits(rnd.choice([8, 64, 128]))) & M256
    return rnd.getrandbits(256)
def rshift():
    return rnd.choice([0, 1, 7, 8, 31, 32, 63, 64, 65, 96, 127, 128, 129, 160, 191, 192, 193, 254, 255, 256, 257, 300, 1 << 64, (1 << 64) + 5, M256, rnd.getrandbits(8), rnd.getrandbits(9)])
def ridx():
    return rnd.choice([0, 1, 2, 7, 8, 14, 15, 16, 23, 24, 29, 30, 31, 32, 33, 255, 1 << 64, (1 << 64) + 2, M256, rnd.getrandbits(5)])
ex = evm.ExactOps()
backs = [evm.GoOps('v132', 'geth'), evm.GoOps('v132', 'bor'), evm.GoOps('v124', 'geth')]
bad = 0; count = 0
G.TAGS = set()
for i in range(N):
    a, b, m = rv(), rv(), rv()
    cases = [('ADD', (a, b)), ('SUB', (a, b)), ('MUL', (a, b)), ('DIV', (a, b)), ('SDIV', (a, b)), ('MOD', (a, b)), ('SMOD', (a, b)),
             ('MULMOD', (a, b, m)), ('MULMOD', (a, b, M256)), ('LT', (a, b)), ('GT', (a, b)), ('SLT', (a, b)), ('SGT', (a, b)),
             ('EQ', (a, b)), ('SIGNEXTEND', (ridx(), a)), ('BYTE', (ridx(), a)), ('SHL', (rshift(), a)), ('SHR', (rshift(), a)),
             ('SAR', (rshift(), a)), ('NOT', (a,)), ('ISZERO', (a,))]
    for name, args in cases:
        want = getattr(ex, name)(*args)
        for bk in backs:
            if i % 7 == 0: bk.reset()
            got = getattr(bk, name)(*args)
            count += 1
            if got != want:
                bad += 1
                if bad < 20: print('DIFF', bk.name, name, [hex(x) for x in args], hex(want), hex(got))
print(json.dumps({'seed_cases': N, 'comparisons': count, 'diffs': bad, 'tags_seen': len(G.TAGS)}))
print(sorted(G.TAGS))
