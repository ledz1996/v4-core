"""Model chain for site B (src/libraries/SqrtPriceMath.sol:234-253 with FullMath.mulDiv on the literal 2^96, and the
comparison of src/libraries/SwapMath.sol:69): blocks 0x59e2, 0x5810, 0x585b, 0x5860 (wide) or 0x5881 (narrow), 0x5a34,
0x5079, 0x4cb3. Entry stack: the pyevm.py block trace of the nominal attacker swap at the entry of 0x59e2, with the
liquidity, the two prices and the amount-less-fee word replaced per run.
usage: python3 -I mB.py <nruns> <seed> [fault]"""
import sys, os, json, random, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
NR = int(sys.argv[1]); SEED = int(sys.argv[2]); FAULT = sys.argv[3] if len(sys.argv) > 3 else None
import mchain40 as MC, fresh40 as F, cases40 as K, chain40 as C, hx40 as H
W = H.W
CHAIN = [0x59e2, 0x5810, 0x585b, 0x5860, 0x5881, 0x5a34, 0x5079, 0x4cb3]
t0 = time.time()
PB = {b: MC.prepare(b, os.path.join(W, 'out', 'model', 'tables.json')) for b in CHAIN}
streams = {hex(b): {'equal': P['equal'], 'gccLines': P['gccLines'], 'clangLines': P['clangLines'], 'kind': P['kind'], 'sites': P['per']} for b, P in PB.items()}
print('prepared', {k: v['equal'] for k, v in streams.items()}, round(time.time() - t0, 1), flush=True)
# entry stack from the opcode trace of the nominal call
wd = C.py_run(K.siteB(K.L0, -1000), blockstarts={0x59e2, 0x4cb3, 0x4fb2})
ent = [x for x in wd.btrace if x[1] == 0x59e2][-1]; st0 = list(ent[2])
endt = [x for x in wd.btrace if x[1] in (0x4fb2,)]
iL = len(st0) - 1 - st0[::-1].index(K.L0); iA = len(st0) - 1 - st0[::-1].index(K.PLO); iB = len(st0) - 1 - st0[::-1].index(K.PHI)
i997 = len(st0) - 1 - st0[::-1].index(997)
print('entry depth', len(st0), 'positions L, PA, PB, amountLessFee from top', len(st0) - iL, len(st0) - iA, len(st0) - iB, len(st0) - i997, flush=True)
FAULTS = {
 'wide-high-limb-dropped': {0x5860: 'HIGHLIMB'},
 'q96-as-q95': {0x5860: 'Q95'},
 'rounding-inverted': {0x5a34: 'ROUND'},
 'stale-entry-slot': {},
}
rnd = random.Random(SEED)
U160 = (1 << 160) - 1
def operands(i):
    r = i % 10
    PA, PB_ = K.PLO, K.PHI; L = K.L0; less = 997
    if i < 12:
        L = [K.L0, K.L0 - 1, K.L0 + 1][i % 3]; less = [997, 0, 996, 998][i // 3]            # amounts 1000, 1, 999, 1001 after the 0.3 percent fee
        return PA, PB_, L, less, 'nominal-edge'
    if r == 0: return PA, PB_, rnd.choice([K.L0, K.L0 - 1, K.L0 + 1, K.L0 + rnd.getrandbits(40), (1 << 128) - 1, 1 << 127]), rnd.choice([0, 1, 996, 997, 998, rnd.getrandbits(128)]), 'attacker-L-edge'
    if r in (1, 2):
        # product exactly at 2^256 +- small: pick a price difference d, L = ceil(2^256 / d) + k
        d = rnd.getrandbits(rnd.choice([129, 140, 150, 159, 160])) | 1 << 128
        d = min(d, U160 - 1); PA = rnd.randrange(1, U160 - d + 1); PB_ = PA + d
        L = -(-(1 << 256) // d) + rnd.choice([-2, -1, 0, 1, 2, rnd.getrandbits(20)])
        L = max(1, min(L, (1 << 128) - 1))
        if rnd.random() < 0.5: PA, PB_ = PB_, PA
        return PA, PB_, L, rnd.choice([0, 1, 997, rnd.getrandbits(160), rnd.getrandbits(200)]), 'boundary-2^256'
    if r in (3, 4):
        # wide product, result near the amount-less-fee word (comparison edge of SwapMath.sol:69)
        PA = rnd.randrange(1, U160); PB_ = rnd.randrange(1, U160); L = rnd.getrandbits(128) | 1 << 127
        am = -(-(L * abs(PA - PB_)) // F.Q96)
        return PA, PB_, L, (am + rnd.choice([-1, 0, 1])) % (1 << 256), 'compare-edge'
    if r == 5:
        # remainder zero or one: difference a multiple of 2^96 / gcd
        k = rnd.getrandbits(60) + 1; L = (rnd.getrandbits(100) << 28) | (1 << 127); d = (k << 68) % U160 or 1 << 96
        PA = rnd.randrange(1, U160 - d + 1); return PA, PA + d, L, rnd.getrandbits(160), 'remainder-zero'
    if r == 6: return rnd.randrange(1, U160), rnd.randrange(1, U160), rnd.getrandbits(rnd.choice([1, 64, 96, 97, 127, 128])), rnd.getrandbits(rnd.choice([8, 64, 128, 255])), 'random-narrow-or-wide'
    if r == 7:
        PA = rnd.choice([1, F.MIN_SQRT_PRICE, F.MAX_SQRT_PRICE - 1, U160]); PB_ = rnd.choice([1, F.MIN_SQRT_PRICE, F.MAX_SQRT_PRICE - 1, U160, PA])
        return PA, PB_, rnd.choice([0, 1, (1 << 128) - 1, 1 << 96, (1 << 96) - 1]), rnd.choice([0, 1, M_]), 'extremes'
    # dirty high bits above 160 and 128 in the three operands: the block masks them (SqrtPriceMath.sol:216-217, :241)
    PA = rnd.randrange(1, U160); PB_ = rnd.randrange(1, U160); L = rnd.getrandbits(128)
    return PA | (rnd.getrandbits(96) << 160), PB_ | (rnd.getrandbits(96) << 160), L, rnd.getrandbits(256), 'dirty-high-bits'
M_ = (1 << 256) - 1
stats = {'runs': 0, 'bad': 0, 'kinds': {}, 'paths': {}, 'wide': 0, 'revertRequire': 0, 'succ': {}}; ex = []
TF = {'wide-high-limb-dropped': [('shl r12,0x20', 'xor r12d,r12d')],
      'wide-top-limb-always-zero': [('shld r13,r12,0x20', 'xor r13d,r13d')],
      'q96-as-q95': [('shrd rsi,rcx,0x20', 'shrd rsi,rcx,0x1f'), ('shrd rcx,rdi,0x20', 'shrd rcx,rdi,0x1f'), ('shr rdi,0x20', 'shr rdi,0x1f')],
      'rounding-inverted': [('setne al', 'sete al')],
      'mulmod-literal-cross-term-dropped': [('add r9d,r10d', 'nop')],
      }
if FAULT in TF:
    MC.TEXTFAULT[0] = TF[FAULT]
for i in range(NR):
    PA, PB_, L, less, tag = operands(i)
    st = list(st0); st[iL] = L; st[iA] = PA; st[iB] = PB_; st[i997] = less
    if FAULT == 'stale-entry-slot' and i % 2:
        # planted fault 5: the price word at block entry is the one of the run before (a stale stack slot)
        st[iB] = operands(i - 1)[1]
    pa, pb, l = PA & U160, PB_ & U160, L & ((1 << 128) - 1)
    prod = l * abs(pa - pb)
    store = {}
    MC.RUN['fault'] = FAULT
    try:
        path, succ, st2, bad = MC.run_chain(PB, 0x59e2, st, rnd, store, stop_at={0x4fb2, 0x4cbb, 0x330})
    except Exception as e_:
        stats['bad'] += 1; ex.append({'run': i, 'tag': tag, 'exception': str(e_)[:200]}); continue
    stats['runs'] += 1; stats['kinds'][tag] = stats['kinds'].get(tag, 0) + 1
    key = '>'.join(hex(b) for b in path); stats['paths'][key] = stats['paths'].get(key, 0) + 1
    stats['succ'][hex(succ) if isinstance(succ, int) else succ] = stats['succ'].get(hex(succ) if isinstance(succ, int) else succ, 0) + 1
    # expectation written fresh: FullMath.sol:30 require(denominator > prod1), SqrtPriceMath.sol:250-252, SwapMath.sol:69
    fb = []
    if prod >> 256 >= F.Q96:
        stats['revertRequire'] += 1
        if succ != 0x330: fb.append(('expected the require of FullMath.sol:30 to fail', hex(succ) if isinstance(succ, int) else succ))
    else:
        am = -(-prod // F.Q96)
        wide = prod >= 1 << 256; stats['wide'] += int(wide)
        if (0x5860 in path) != wide: fb.append(('wide branch', wide, key))
        want = 0x4fb2 if less < am else 0x4cbb          # 0x4cb3: LT(amountRemainingLessFee, amountIn) -> JUMPI 0x4fb2
        if succ != want: fb.append(('successor of the comparison', hex(succ) if isinstance(succ, int) else succ, hex(want)))
        if st2 is None or am not in st2[-8:]: fb.append(('amountIn word missing', hex(am)))
    if bad or fb:
        stats['bad'] += 1
        if len(ex) < 12: ex.append({'run': i, 'tag': tag, 'L': hex(L), 'PA': hex(PA), 'PB': hex(PB_), 'less': hex(less), 'vsPyevm': bad[:3], 'vsFresh': [str(x) for x in fb]})
out = {'seed': SEED, 'fault': FAULT, 'chain': [hex(b) for b in CHAIN], 'streams': streams, 'stats': stats, 'faultPatternHits': MC.FAULTHITS[0], 'examples': ex, 'seconds': round(time.time() - t0, 1),
       'entryDepth': len(st0), 'amountInWordIndexFromTop': None}
json.dump(out, open(os.path.join(W, 'out', 'model', 'mB%s-s%d.json' % ('-' + FAULT if FAULT else '', SEED)), 'w'), indent=1)
print(json.dumps({k: v for k, v in out.items() if k not in ('streams',)}, indent=0)[:3000])
