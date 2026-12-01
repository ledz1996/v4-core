"""Model chain for donate (src/libraries/Pool.sol:466-480 with SafeCast.toInt128 and toBalanceDelta): blocks 0x27cf, 0x27f0,
0x30aa, 0x30c3, 0x27fb, 0x2806, 0x2907, 0x2826, 0x28f2, stopping at 0x282c (the accounting that follows), 0x291b
(NoLiquidityToReceiveFees) or 0x30c8 (SafeCast). Entry stack: the pyevm.py block trace of donate(11, 13) in pool 0x3783b51e
on its state at block 126,727,302, at the entry of 0x27cf, with the two amounts replaced per run; liquidity and the two fee
growth words are served to SLOAD from a Python dict and written by SSTORE.
usage: python3 -I mD.py <nruns> <seed> [fault]"""
import sys, os, json, random, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
NR = int(sys.argv[1]); SEED = int(sys.argv[2]); FAULT = sys.argv[3] if len(sys.argv) > 3 else None
import mchain40 as MC, fresh40 as F, cases40 as K, chain40 as C, hx40 as H
W = H.W; M = (1 << 256) - 1; M128 = (1 << 128) - 1
CHAIN = [0x27cf, 0x27f0, 0x30aa, 0x30c3, 0x27fb, 0x2806, 0x2907, 0x2826, 0x28f2]
t0 = time.time()
PB = {b: MC.prepare(b, os.path.join(W, 'out', 'model', 'tables.json')) for b in CHAIN}
streams = {hex(b): {'equal': P['equal'], 'gccLines': P['gccLines'], 'clangLines': P['clangLines'], 'kind': P['kind'], 'sites': P['per']} for b, P in PB.items()}
print('prepared', {k: v['equal'] for k, v in streams.items()}, round(time.time() - t0, 1), flush=True)
wd = C.py_run(K.donate(11, 13), storage=K.POOL_STORAGE, blockstarts={0x27cf, 0x282c})
ent = [x for x in wd.btrace if x[1] == 0x27cf][-1]; st0 = list(ent[2])
i0 = [i for i, v in enumerate(st0) if v == 11]; i1 = [i for i, v in enumerate(st0) if v == 13]; ib = [i for i, v in enumerate(st0) if v == K.PBASE]
end0 = [x for x in wd.btrace if x[1] == 0x282c][-1][2]
print('entry depth', len(st0), 'amount0 at', i0, 'amount1 at', i1, 'state slot at', ib, 'exit depth', len(end0), flush=True)
BASE = K.PBASE
rnd = random.Random(SEED)
def operands(i):
    L0 = K.PS['L']
    A = [1, 1 << 64, 1 << 127, M128]; LL = [1, 1 << 127]
    if i < 32:
        a0 = A[i % 4]; a1 = A[(i // 4) % 4]; L = LL[(i // 16) % 2]
        return a0, a1, L, K.PS['fg0'], K.PS['fg1'], 'task-edge'
    r = i % 10
    if r == 0: return 1, 1, L0, K.PS['fg0'], K.PS['fg1'], 'nominal'
    if r == 1: return rnd.choice([0, 1, 2]), rnd.choice([0, 1, 2]), rnd.choice([0, 1, 2, L0]), rnd.getrandbits(256), rnd.getrandbits(256), 'small'
    if r == 2: return rnd.choice([(1 << 127) - 1, 1 << 127, (1 << 127) + 1, M128, 1 << 128, M]), rnd.choice([1, (1 << 127) - 1, 1 << 127, rnd.getrandbits(256)]), rnd.choice([1, 1 << 127, M128]), rnd.getrandbits(256), rnd.getrandbits(256), 'cast-edge'
    if r == 3: return rnd.getrandbits(127), rnd.getrandbits(127), rnd.choice([1, 1 << 127, M128, (1 << 127) - 1]), M - rnd.getrandbits(100), M - rnd.getrandbits(130), 'feegrowth-wrap'
    if r == 4:
        L = rnd.getrandbits(rnd.choice([1, 8, 64, 65, 96, 127, 128])) or 1; k = rnd.getrandbits(60)
        return (k * L) & ((1 << 127) - 1), ((k * L) >> 1) & ((1 << 127) - 1), L, rnd.getrandbits(256), rnd.getrandbits(256), 'divisible'
    if r == 5: return rnd.getrandbits(127), 0, rnd.getrandbits(128) or 1, rnd.getrandbits(256), rnd.getrandbits(256), 'amount1-zero'
    if r == 6: return 0, rnd.getrandbits(127), rnd.getrandbits(128) or 1, rnd.getrandbits(256), rnd.getrandbits(256), 'amount0-zero'
    if r == 7: return rnd.getrandbits(127), rnd.getrandbits(127), (rnd.getrandbits(128) or 1) | (rnd.getrandbits(128) << 128), rnd.getrandbits(256), rnd.getrandbits(256), 'liquidity-slot-dirty-high'
    return rnd.getrandbits(rnd.choice([8, 64, 100, 127])), rnd.getrandbits(rnd.choice([8, 64, 100, 127])), rnd.getrandbits(rnd.choice([8, 64, 100, 128])) or 1, rnd.getrandbits(256), rnd.getrandbits(256), 'random'
TFX = {'feegrowth-quotient-128-bits': [('adc r10,QWORD PTR [rbp+0x30]', 'adc r10,0x0'), ('adc r11,QWORD PTR [rbp+0x38]', 'adc r11,0x0')],
       'sstore-value-is-quotient-only': [('add r8,QWORD PTR [rbp+0x20]', 'mov r8,QWORD PTR [rbp+0x20]')],
       'shift-128-takes-one-limb': [('mov r11,QWORD PTR [rbp-0xf8]', 'xor r11d,r11d')]}
if FAULT in TFX:
    MC.TEXTFAULT[0] = TFX[FAULT]
stats = {'runs': 0, 'bad': 0, 'kinds': {}, 'paths': {}, 'succ': {}, 'sstore': 0}; ex = []
for i in range(NR):
    a0, a1, L, fg0, fg1, tag = operands(i)
    st = list(st0)
    for j in i0: st[j] = a0
    for j in i1: st[j] = a1
    if FAULT == 'stale-entry-slot' and i % 2:
        pa = operands(i - 1)
        for j in i1: st[j] = pa[1]
    store = {BASE + 3: L, BASE + 1: fg0, BASE + 2: fg1}
    MC.RUN['fault'] = FAULT
    if FAULT == 'sload-liquidity-stale':
        pass
    try:
        path, succ, st2, bad = MC.run_chain(PB, 0x27cf, st, rnd, store, stop_at={0x282c, 0x291b, 0x30c8})
    except Exception as e_:
        stats['bad'] += 1; ex.append({'run': i, 'tag': tag, 'exception': str(e_)[:300]}); continue
    stats['runs'] += 1; stats['kinds'][tag] = stats['kinds'].get(tag, 0) + 1
    key = '>'.join(hex(b) for b in path); stats['paths'][key] = stats['paths'].get(key, 0) + 1
    sk = hex(succ) if isinstance(succ, int) else str(succ); stats['succ'][sk] = stats['succ'].get(sk, 0) + 1
    stats['sstore'] += sum(1 for c in MC.RUN['calls'] if c[0] == 'sstore')
    # expectation written fresh from Pool.sol:466-480
    fb = []; Lm = L & M128
    if Lm == 0: want = 0x291b
    elif a0 >= 1 << 127 or a1 >= 1 << 127: want = 0x30c8
    else: want = 0x282c
    if succ != want: fb.append(('successor', sk, hex(want)))
    if want == 0x282c and succ == want:
        e0 = (fg0 + ((a0 << 128) & M) // Lm) & M if a0 else fg0; e1 = (fg1 + ((a1 << 128) & M) // Lm) & M if a1 else fg1
        if store.get(BASE + 1) != e0: fb.append(('feeGrowthGlobal0', hex(store.get(BASE + 1, 0)), hex(e0)))
        if store.get(BASE + 2) != e1: fb.append(('feeGrowthGlobal1', hex(store.get(BASE + 2, 0)), hex(e1)))
        if store.get(BASE + 3) != L: fb.append(('liquidity slot changed',))
        delta = (((-a0) & M128) << 128) | ((-a1) & M128)
        if delta not in st2: fb.append(('delta word missing', hex(delta)))
        if len(store) != 3: fb.append(('extra slot written', len(store)))
    if bad or fb:
        stats['bad'] += 1
        if len(ex) < 12: ex.append({'run': i, 'tag': tag, 'a0': hex(a0), 'a1': hex(a1), 'L': hex(L), 'vsPyevm': bad[:3], 'vsFresh': [str(x) for x in fb]})
out = {'seed': SEED, 'fault': FAULT, 'chain': [hex(b) for b in CHAIN], 'streams': streams, 'stats': stats, 'faultPatternHits': MC.FAULTHITS[0], 'examples': ex, 'seconds': round(time.time() - t0, 1), 'entryDepth': len(st0)}
json.dump(out, open(os.path.join(W, 'out', 'model', 'mD%s-s%d.json' % ('-' + FAULT if FAULT else '', SEED)), 'w'), indent=1)
print(json.dumps({k: v for k, v in out.items() if k not in ('streams',)}, indent=0)[:2500])
