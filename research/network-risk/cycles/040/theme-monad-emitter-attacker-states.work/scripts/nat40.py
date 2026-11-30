"""End-to-end native runs: the attacker calls and their edges through Monad's interpreter and Monad's native compiler
(monad v0.16.7 source built here with clang, cycle 27 harness hxf), on this machine's processor. Every scenario is one
transaction: unlock, the calls, settlement of the deltas, four extsload reads. Checked per scenario: the two engines' dumps
are identical (harness), and the native words equal fresh40.py: the swap or donate return word, slot0, both fee growth words
and liquidity after, and for site B the mint amounts. No pyevm.py or v4math.py is involved in the expectation.
usage: python3 -I nat40.py <siteB|donate|exout> <n> <seed> [fault]"""
import sys, os, json, random, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hx40 as H, fresh40 as F, cases40 as K
KIND, N, SEED = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); FAULT = sys.argv[4] if len(sys.argv) > 4 else None
W = H.W; M = (1 << 256) - 1; M128 = (1 << 128) - 1; U160 = (1 << 160) - 1
rnd = random.Random(SEED)
def bd(d0, d1): return (((d0 & M128) << 128) | (d1 & M128))
def slot0(p): return p['price'] | ((p['tick'] & 0xffffff) << 160) | (p['fee'] << 208)
# Planted faults: the expectation side is made wrong in one place; a difference between native words and the expectation is
# flagged whichever side is wrong, so the count shows how many of these inputs can tell the fault from correct arithmetic.
if FAULT:
    _a1 = F.amount1_delta; _don = F.donate; _mdu = F.muldiv_up
    if FAULT == 'wide-high-limb-dropped':
        def a1(pa, pb, L, up):
            n = abs(pa - pb); p = (L * n) % (1 << 256)
            return -(-p // F.Q96) if up else p // F.Q96
        F.amount1_delta = a1
    elif FAULT == 'q96-as-q95':
        def a1(pa, pb, L, up):
            n = abs(pa - pb); return -(-(L * n) // (1 << 95)) if up else L * n // (1 << 95)
        F.amount1_delta = a1
    elif FAULT == 'rounding-inverted':
        F.amount1_delta = lambda pa, pb, L, up: _a1(pa, pb, L, not up)
    elif FAULT == 'feegrowth-quotient-128-bits':
        def don(pool, a0, a1):
            L = pool['L']; f0, f1 = pool['fg0'], pool['fg1']; r = _don(pool, a0, a1)
            if a0 > 0: pool['fg0'] = (f0 + (((a0 * F.Q128) % F.U256 // L) & ((1 << 128) - 1))) % F.U256
            if a1 > 0: pool['fg1'] = (f1 + (((a1 * F.Q128) % F.U256 // L) & ((1 << 128) - 1))) % F.U256
            return r
        F.donate = don
    elif FAULT == 'exact-output-fee-rounded-down':
        F.muldiv_up = lambda a, b, d: F.muldiv(a, b, d) if d != 0 and b <= 10 ** 6 and d <= 10 ** 6 else _mdu(a, b, d)
    else: raise SystemExit('unknown fault')
# ---- scenario generators: return (script, storage or None, expectation function(dump) -> list of differences, tag)
def gen_siteB(i):
    fee = 3000; ts = 32767; lo, hi = K.LO, K.HI; L = K.L0; amt = -1000; tag = 'nominal'
    AM = [1, 999, 1000, 1001]
    less_to_target = None
    if i < 12:
        L = [K.L0, K.L0 - 1, K.L0 + 1][i % 3]; amt = -AM[i // 3]; tag = 'task-edge'
    else:
        r = i % 8
        if r == 0: L = K.L0 + rnd.choice([-1, 0, 1]); amt = -rnd.choice(AM + [rnd.getrandbits(40) + 1]); tag = 'L-edge'
        elif r == 1:
            # first amount whose fee product amount * (1e6 - fee) reaches 2^256, and its neighbours (FullMath.mulDiv wide path at SwapMath.sol:65)
            a = -(-(1 << 256) // (10 ** 6 - fee)); amt = -min((1 << 255) - 1, a + rnd.choice([-1, 0, 1])); L = K.L0 + rnd.choice([-1, 0, 1]); tag = 'fee-product-2^256'
            if -amt >= 1 << 255: amt = -((1 << 255) - 1)
        elif r == 2:
            # first amount that reaches the target of the wide step: amount less fee >= amountIn to the target
            L = K.L0 + rnd.choice([0, 1, rnd.getrandbits(30)]); ain = -(-(L * (K.PHI - K.PLO)) // F.Q96)
            a = -(-(ain * 10 ** 6) // (10 ** 6 - fee)); amt = -(a + rnd.choice([-2, -1, 0, 1, 2])); tag = 'reaches-target'
        elif r in (3, 4):
            # other ranges and spacings, liquidity at the 2^256 boundary of that range
            ts = rnd.choice([32767, 16384, 10000, 2000, 200, 60]); nmax = 887272 // ts
            a_ = rnd.randrange(-nmax + 1, nmax - 1); b_ = rnd.randrange(a_ + 1, nmax + 1); lo, hi = a_ * ts, b_ * ts
            d = F.sqrt_at_tick(hi) - F.sqrt_at_tick(lo)
            Lb = -(-(1 << 256) // d)
            mx = ((1 << 128) - 1) // (887272 // ts - (-887272 // ts) + 1)        # tickSpacingToMaxLiquidityPerTick bound, not exact: clamp below
            L = Lb + rnd.choice([-1, 0, 1]) if Lb < mx else rnd.randrange(1, mx)
            fee = rnd.choice([0, 1, 100, 500, 3000, 10000, 999999, 1000000]); amt = -rnd.choice([1, 1000, rnd.getrandbits(64) + 1, rnd.getrandbits(160) + 1, rnd.getrandbits(254) + 1]); tag = 'other-range'
        elif r == 5: L = rnd.randrange(K.L0, 1 << 100); amt = -(rnd.getrandbits(rnd.choice([10, 64, 100, 127])) + 1); tag = 'wide-random'
        elif r == 6: L = rnd.randrange(1, K.L0); amt = -(rnd.getrandbits(rnd.choice([10, 64, 100])) + 1); tag = 'narrow-random'
        else: L = K.L0 + rnd.getrandbits(20); amt = rnd.choice([1, 1000, rnd.getrandbits(30) + 1]); tag = 'exact-output-in-wide-range'
    script = K.siteB(L, amt, fee=fee, ts=ts, lo=lo, hi=hi)
    def expect(nat):
        diffs = []; steps = nat['steps']
        mint = [s for s in steps if s[0] == 'step'][1]; sw = [s for s in steps if s[0] == 'step'][2]; ext = [s for s in steps if s[0] == 'step'][3:]
        pool = K.siteB_model(L, fee=fee, ts=ts, lo=lo, hi=hi)
        # mint below the range: amount0 = getAmount0Delta(lower, upper, L, roundUp) (SqrtPriceMath.sol:263-277 through Pool.sol modifyLiquidity)
        try:
            a0 = F.amount0_delta(F.sqrt_at_tick(lo), F.sqrt_at_tick(hi), L, True); F.i128(-a0); mint_ok = True
        except F.Revert: mint_ok = False
        if (mint[1] == 'success') != mint_ok:
            # tickSpacingToMaxLiquidityPerTick can also reject the mint; the fresh model does not carry that bound
            if mint[1] != 'success' and L > ((1 << 128) - 1) // (887272 // ts * 2 + 1): return diffs, 'mint-rejected-max-liquidity'
            diffs.append(('mint status', mint[1], mint_ok)); return diffs, 'mint'
        if not mint_ok: return diffs, 'mint-revert'
        if mint[2][:64] != '%064x' % bd(-a0, 0): diffs.append(('mint delta', mint[2][:64], '%064x' % bd(-a0, 0)))
        try:
            d0, d1, _ = F.swap(pool, False, amt, F.MAX_SQRT_PRICE - 1, ts); ok = True
        except F.Revert as e: ok = False; why = str(e)
        if (sw[1] == 'success') != ok: diffs.append(('swap status', sw[1], ok)); return diffs, 'swap-status'
        if not ok: return diffs, 'swap-revert:' + why
        if sw[2] != '%064x' % bd(d0, d1): diffs.append(('swap delta', sw[2], '%064x' % bd(d0, d1)))
        want = [slot0(pool), pool['fg0'], pool['fg1'], pool['L']]
        for j, (e_, wv) in enumerate(zip(ext, want)):
            if e_[2] != '%064x' % wv: diffs.append(('slot+%d' % j, e_[2], '%064x' % wv))
        wide = any(s['wideAmount1'] for s in pool['steps'])
        return diffs, 'swap-ok-wide' if wide else 'swap-ok-narrow'
    return script, None, expect, tag
def gen_donate(i):
    A = [1, 1 << 64, 1 << 127, M128]; LL = [1, 1 << 127]
    fg0, fg1 = K.PS['fg0'], K.PS['fg1']; L = K.PS['L']
    if i < 32: a0 = A[i % 4]; a1 = A[(i // 4) % 4]; L = LL[(i // 16) % 2]; tag = 'task-edge'
    else:
        r = i % 8
        if r == 0: a0, a1, tag = 1, 1, 'nominal'
        elif r == 1: a0, a1, L, tag = rnd.choice([0, 1, 2]), rnd.choice([0, 1, 2]), rnd.choice([0, 1, 2, L]), 'small'
        elif r == 2: a0, a1, L, tag = rnd.choice([(1 << 127) - 1, 1 << 127, M128, 1 << 128, M]), rnd.choice([1, (1 << 127) - 1, 1 << 127]), rnd.choice([1, 1 << 127, M128]), 'cast-edge'
        elif r == 3: a0, a1, L, fg0, fg1, tag = rnd.getrandbits(127), rnd.getrandbits(127), rnd.choice([1, 1 << 127, M128]), M - rnd.getrandbits(100), M - rnd.getrandbits(130), 'feegrowth-wrap'
        elif r == 4: a0, a1, L, tag = rnd.getrandbits(127), 0, rnd.getrandbits(128) or 1, 'amount1-zero'
        elif r == 5: a0, a1, L, tag = 0, rnd.getrandbits(127), rnd.getrandbits(128) or 1, 'amount0-zero'
        else: a0, a1, L, fg0, fg1, tag = rnd.getrandbits(rnd.choice([8, 64, 100, 127])), rnd.getrandbits(rnd.choice([8, 64, 100, 127])), rnd.getrandbits(rnd.choice([8, 64, 100, 128])) or 1, rnd.getrandbits(256), rnd.getrandbits(256), 'random'
    storage = K.storage_with({K.PBASE + 1: fg0, K.PBASE + 2: fg1, K.PBASE + 3: L})
    script = K.donate(a0, a1)
    def expect(nat):
        diffs = []; st = [s for s in nat['steps'] if s[0] == 'step']; dn = st[0]; ext = st[1:]
        pool = {'L': L, 'fg0': fg0, 'fg1': fg1}
        try: d0, d1 = F.donate(pool, a0, a1); ok = True
        except F.Revert as e: ok = False; why = str(e)
        if (dn[1] == 'success') != ok: diffs.append(('donate status', dn[1], ok)); return diffs, 'status'
        if ok and dn[2] != '%064x' % bd(d0, d1): diffs.append(('donate delta', dn[2], '%064x' % bd(d0, d1)))
        want = [K.POOL_STORAGE[K.PBASE], pool['fg0'], pool['fg1'], L]
        for j, (e_, wv) in enumerate(zip(ext, want)):
            if e_[2] != '%064x' % wv: diffs.append(('slot+%d' % j, e_[2], '%064x' % wv))
        if ok and len(nat['logs']) != 1: diffs.append(('donate event count', len(nat['logs'])))
        if ok and nat['logs'] and not nat['logs'][0][-1].startswith(('%064x' % a0)[:20]): diffs.append(('donate event data', nat['logs'][0][-1]))
        return diffs, 'ok' if ok else 'revert:' + why
    return script, storage, expect, tag
def gen_exout(i):
    zfo = bool(i & 1); pm = K.pool_model(); over = {}
    if i < 16: amt = [1, 999, 1000, 1001][(i >> 1) % 4] * (1 if i < 8 else -1); lim = None; tag = 'task-edge'
    else:
        r = (i >> 1) % 8
        lim = None
        if r == 0: amt = rnd.randrange(1, 10 ** 6); tag = 'small'
        elif r == 1: amt = rnd.randrange(1, 1 << rnd.choice([40, 60, 70, 80])); tag = 'medium (may cross ticks)'
        elif r == 2: amt = rnd.randrange(1, 1 << rnd.choice([90, 100, 127, 200, 254])); tag = 'large'
        elif r == 3:
            amt = rnd.randrange(1, 1 << 70); t = pm['tick'] + (-rnd.randrange(1, 400) if zfo else rnd.randrange(1, 400)); lim = F.sqrt_at_tick(t) + rnd.choice([-1, 0, 1]); tag = 'with-limit'
        elif r == 4:
            Lx = rnd.choice([1, 2, 1 << 64, 1 << 100, M128 >> 1]); over = {K.PBASE + 3: Lx}; pm['L'] = Lx; amt = rnd.randrange(1, 1 << rnd.choice([10, 64, 120])); tag = 'liquidity-override'
        elif r == 5: amt = -rnd.randrange(1, 1 << rnd.choice([20, 70, 127])); tag = 'exact-input-control'
        elif r == 6:
            # the output that exactly empties the step to the next tick, and one either side
            tn, _ = F.next_tick_in_word(pm['bitmap'], pm['tick'], 1, zfo); pn = F.sqrt_at_tick(max(F.MIN_TICK, min(F.MAX_TICK, tn)))
            full = F.amount1_delta(pn, pm['price'], pm['L'], False) if zfo else F.amount0_delta(pm['price'], pn, pm['L'], False)
            amt = max(1, full + rnd.choice([-1, 0, 1])); tag = 'output-to-next-tick'
        else: amt = rnd.choice([1, 2, 3, (1 << 127) - 1, 1 << 127, (1 << 255) - 1]); tag = 'extremes'
    lim_ = lim if lim is not None else (F.MIN_SQRT_PRICE + 1 if zfo else F.MAX_SQRT_PRICE - 1)
    storage = K.storage_with(over); script = K.exout(zfo, amt, lim_)
    def expect(nat):
        diffs = []; st = [s for s in nat['steps'] if s[0] == 'step']; sw = st[0]; ext = st[1:]
        pool = dict(pm, ticks={k: list(v) for k, v in pm['ticks'].items()})
        try: d0, d1, _ = F.swap(pool, zfo, amt, lim_, 1); ok = True
        except F.Revert as e: ok = False; why = str(e)
        if (sw[1] == 'success') != ok: diffs.append(('swap status', sw[1], ok, amt)); return diffs, 'status'
        if not ok: return diffs, 'revert:' + why
        if sw[2] != '%064x' % bd(d0, d1): diffs.append(('swap delta', sw[2], '%064x' % bd(d0, d1)))
        want = [slot0(pool), pool['fg0'], pool['fg1'], pool['L']]
        for j, (e_, wv) in enumerate(zip(ext, want)):
            if e_[2] != '%064x' % wv: diffs.append(('slot+%d' % j, e_[2], '%064x' % wv))
        return diffs, ('exact-output' if amt > 0 else 'exact-input') + ('-multi-step' if len(pool['steps']) > 1 else '-one-step')
    return script, storage, expect, tag
GEN = {'siteB': gen_siteB, 'donate': gen_donate, 'exout': gen_exout}[KIND]
# planted faults in the expectation side are not meaningful; faults are planted in the native words read back (see faults40.py)
stats = {'scenarios': 0, 'engineDiff': 0, 'freshDiff': 0, 'tags': {}, 'outcomes': {}, 'txReverted': 0}; mism = []
t0 = time.time(); BATCH = 250
os.makedirs(os.path.join(W, 'out', 'native'), exist_ok=True)
i = 0
while i < N:
    items = [GEN(j) for j in range(i, min(N, i + BATCH))]
    # scenarios with the same storage share a harness process; group by storage identity
    groups = {}
    for j, it in enumerate(items): groups.setdefault(json.dumps(sorted((it[1] or {}).items())), []).append((i + j, it))
    for gk, g in groups.items():
        txt = H.run(H.world(g[0][1][1]), ''.join(H.scen('c%d' % idx, it[0]) for idx, it in g), '%s%s-%d-%d' % (KIND, FAULT or '', SEED, g[0][0]))
        res = H.parse(txt); assert len(res) == len(g), (len(res), len(g))
        for (idx, it), r in zip(g, res):
            stats['scenarios'] += 1; stats['tags'][it[3]] = stats['tags'].get(it[3], 0) + 1
            nat = H.fields(r['native'])
            if not r['same']: stats['engineDiff'] += 1; mism.append({'i': idx, 'tag': it[3], 'kind': 'engines differ', 'interp': r['interp'][:30], 'native': r['native'][:30]})
            if nat['tx'][0] != 'success': stats['txReverted'] += 1
            diffs, oc = it[2](nat)
            stats['outcomes'][oc] = stats['outcomes'].get(oc, 0) + 1
            if diffs: stats['freshDiff'] += 1; mism.append({'i': idx, 'tag': it[3], 'kind': 'native differs from fresh arithmetic', 'diffs': [str(d) for d in diffs], 'script': it[0].hex(), 'native': r['native'][:30]})
    i += BATCH
    if (i // BATCH) % 8 == 0: print(i, stats['engineDiff'], stats['freshDiff'], round(time.time() - t0), flush=True)
out = {'kind': KIND, 'n': N, 'seed': SEED, 'harness': H.HXF, 'stats': stats, 'mismatches': mism, 'seconds': round(time.time() - t0, 1)}
out['fault'] = FAULT
json.dump(out, open(os.path.join(W, 'out', 'native', 'nat-%s%s-s%d.json' % (KIND, '-' + FAULT if FAULT else '', SEED)), 'w'), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != 'mismatches'}, indent=0)); print(json.dumps(mism[:3], indent=0)[:3000])
