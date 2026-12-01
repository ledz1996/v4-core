"""Reads c41.txt files of the plant census and compares every planted replay with the prediction of scripts/model.py.
Usage: analyse.py <out.json> <c41.txt> [more c41.txt ...]   (INVERT=1 plants a fault in the model: the flipped twos of
FullMath.sol:73 is read as 1 where it is 0, i.e. the odd-denominator rule is removed; the mismatch count must rise.)"""
import sys, json, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model import mul_div, mul_div_up, apply_kind, M
INV = os.environ.get('INVERT') == '1'
KN = {0: 'bit0', 1: 'bit255', 2: 'plus1', 3: 'minus1', 4: 'zero', 5: 'ones'}
RET_UP = 0x5c76      # return address of the mulDiv call inside mulDivRoundingUp (PUSH2 at pc 23660)
recs = {}; order = collections.defaultdict(list); plants = []; blocks = {}; H = {}; lit = collections.Counter(); litex = {}
nfiles = 0
for fn in sys.argv[2:]:
    nfiles += 1
    for ln in open(fn):
        f = ln.split()
        if not f: continue
        if f[0] == 'B':
            blocks[int(f[1])] = {'ok': f[2] == 'ok', 'recs': int(f[4]), 'sites': [int(f[6]), int(f[7]), int(f[8])], 'mulmods': int(f[10]), 'wide': int(f[12]), 'steps': int(f[14])}
        elif f[0] == 'R':
            bn, pc, idx, depth, rev, top = int(f[1]), int(f[2]), int(f[3]), int(f[4]), int(f[5]), int(f[6])
            st = [int(x, 16) for x in f[10:]]
            recs[(bn, pc, idx)] = {'depth': depth, 'rev': rev, 'top': top, 'tags': f[7:10], 'stack': st}
            order[bn].append((pc, idx))
        elif f[0] == 'P':
            bn, pc, idx, kind, fired = int(f[1]), int(f[2]), int(f[3]), int(f[4]), int(f[5])
            if f[6] == 'E': plants.append((bn, pc, idx, kind, fired, 'E', ' '.join(f[10:])[:160]))
            else: plants.append((bn, pc, idx, kind, fired, (int(f[6]), int(f[7]), int(f[8]), int(f[9])), f[10]))
        elif f[0] == 'L':
            ad = f[2].lower(); pc = int(f[3]); k = (ad, pc, f[4], f[5], f[6]); lit[k] += int(f[7])
            if k not in litex: litex[k] = (int(f[1]), f[8], f[9], f[10])
        elif f[0] == 'H':
            H[int(f[1])] = {'hash': f[2], 'parent': f[4], 'pre': f[6], 'post': f[8]}
def synthesize():
    """Runs with kinds plus1, minus1, bit255 at pc 22892 did not plant bit0. bit0 writes the same word as plus1 when the
    true word is even and as minus1 when it is odd, so its outcome is copied from that replay. Where a run planted all
    three, the copy rule is checked against the direct bit0 replay."""
    by = {}
    for t in plants: by[(t[0], t[1], t[2], t[3])] = t
    made = checked = wrong = 0
    for (bn, pc, idx), r in recs.items():
        if pc != 22892: continue
        a, b = r['stack'][0], r['stack'][1]
        src = by.get((bn, pc, idx, 2 if ((a * b) % M) % 2 == 0 else 3))
        if src is None: continue
        have = by.get((bn, pc, idx, 0))
        if have is None:
            plants.append((bn, pc, idx, 0, src[4], src[5], src[6])); made += 1
        else:
            checked += 1; wrong += (have[5] != src[5])
    return made, checked, wrong
def operands(pc, st):
    a, b = st[0], st[1]
    if pc == 22892: return a, b, st[4], st[7], (st[10] if st[7] == RET_UP and len(st) > 10 else None)
    if pc == 22921: return a, b, st[2], st[6], (st[9] if st[6] == RET_UP and len(st) > 9 else None)
    return a, b, st[2], RET_UP, st[3]
def predict(pc, st, kind):
    a, b, d, ret, ret2 = operands(pc, st)
    f = mul_div_up if ret == RET_UP else mul_div
    true = f(a, b, d)
    got = f(a, b, d, pc, kind, INV)
    if got == true: return 'same', true, got
    return ('revert' if got[0] == 'revert' else 'diff'), true, got
# join: the 23678 record that follows a 22892 record with the same (a, b, d) in the same frame is the same mulDivRoundingUp call
for bn, lst in order.items():
    pend = {}
    for pc, idx in lst:
        r = recs[(bn, pc, idx)]; a, b, d, ret, ret2 = operands(pc, r['stack'])
        if pc == 22892 and ret == RET_UP: pend[(a, b, d, r['depth'])] = idx
        elif pc == 23678:
            i = pend.pop((a, b, d, r['depth']), None)
            if i is not None:
                recs[(bn, 22892, i)]['up'] = r['stack']
                # the 22921 execution of the same call has the same index as the 22892 one when no wide call reverted before it
                r2 = recs.get((bn, 22921, i))
                if r2 is not None and operands(22921, r2['stack'])[:3] == (a, b, d): r2['up'] = r['stack']
def div_up(x, y): return (x + y - 1) // y if y else 0
KIND_OF = {v: k for k, v in KN.items()}
def downstream(pc, r, true, got, kindname):
    """Why a changed mulDiv result can leave the block unchanged. Returns a label or None.
    c1: SqrtPriceMath.sol:47 casts the result to uint160; the two values are equal after the cast.
    c2: SwapMath.sol:67-69: amountIn for the target price is only compared with amountRemainingLessFee when the target
        is not reached; both values leave the comparison false and line 77 overwrites amountIn."""
    a, b, d, ret, ret2 = operands(pc, r['stack'])
    if got[0] != 'ok' or true[0] != 'ok': return None
    if pc == 22892:
        mm = apply_kind(KIND_OF[kindname], (a * b) % M); p0 = (a * b) & M
        if (mm - p0 - (1 if mm < p0 else 0)) & M == 0: return 'gas-path-256-bit-branch'     # FullMath.sol:33 taken, shorter path
    if ret == RET_UP and ret2 == 0x5d91:
        return 'c1-uint160-cast' if (true[1] & ((1 << 160) - 1)) == (got[1] & ((1 << 160) - 1)) else None
    up = r.get('up')
    if ret == RET_UP and ret2 == 0x5b16 and up is not None and len(up) > 12 and up[6] == 0x4cb1:
        sqrtA, remaining = up[5], up[12]
        at, af = div_up(true[1], sqrtA), div_up(got[1], sqrtA)
        if not remaining >= at and not remaining >= af: return 'c2-comparison-discards'
        return None
    return None
expl = collections.Counter(); explex = {}; single = {}; kinds1 = collections.Counter()
SYN = synthesize()
planted_execs = {(t[0], t[1], t[2]) for t in plants}
tab = collections.Counter(); ex = {}; bad_fired = 0; obscount = collections.Counter()
perblock = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))   # (pc,kind) -> block -> [executions, changed]
unexplained = []; samechanged = []
v2hist = collections.Counter(); parity = collections.Counter(); callers = collections.Counter()
seen_exec = set()
for bn, pc, idx, kind, fired, flags, extra in plants:
    r = recs[(bn, pc, idx)]
    if fired != 1: bad_fired += 1
    pred, true, got = predict(pc, r['stack'], kind)
    a, b, d, ret, ret2 = operands(pc, r['stack'])
    if flags == 'E': obs = 'error'; changed = True
    else:
        changed = any(flags)
        obs = 'none' if not changed else ('receipts' if flags[0] else '') + ('+gas' if flags[2] else '') + ('+state' if flags[3] else '') + ('+bloom' if flags[1] else '')
        if changed and not flags[0] and not flags[2] and flags[3]: obs = 'state-only'
        if changed and not flags[0] and flags[2]: obs = 'gas-no-receipts'
    revd = 'reverted-frame' if r['rev'] >= 0 else 'live'
    k = (pc, KN[kind], pred, revd, 'changed' if changed else 'unchanged')
    tab[k] += 1
    ko = (pc, KN[kind], pred, revd, obs)
    if ko not in ex: ex[ko] = {'block': bn, 'idx': idx, 'a': hex(a), 'b': hex(b), 'd': hex(d), 'ret': hex(ret), 'ret2': hex(ret2) if ret2 is not None else None, 'true': [true[0], hex(true[1]) if true[1] is not None else None], 'faulty': [got[0], hex(got[1]) if got[1] is not None else None], 'firstKey': extra, 'depth': r['depth'], 'rev': r['rev']}
    pb = perblock[(pc, KN[kind])][bn]; pb[0] += 1; pb[1] += 1 if changed else 0
    if pred == 'same' and changed: samechanged.append((bn, pc, idx, KN[kind], obs))
    obscount[(pc, KN[kind], pred, revd, obs)] += 1
    # one example per class in a block where the site ran wide exactly once (so the environment plant hits the same word)
    if pred == 'same': cls1 = 'a-same-result-' + ('odd-denominator' if d & 1 else 'even-denominator')
    elif r['rev'] >= 0: cls1 = 'b-reverted-frame'
    else: cls1 = downstream(pc, r, true, got, KN[kind]) or ('mulDiv-reverts' if pred == 'revert' else 'value-used')
    k1 = (pc, KN[kind], cls1, obs)
    kinds1[k1] += 1
    if k1 not in single and blocks[bn]['sites'][(22892, 22921, 23678).index(pc)] == 1:
        single[k1] = {'block': bn, 'pc': pc, 'kind': KN[kind], 'class': cls1, 'censusDriver': obs, 'a': hex(a), 'b': hex(b), 'd': hex(d), 'v2d': (d & -d).bit_length() - 1,
                      'true': hex(true[1]) if true[1] is not None else true[0], 'faulty': hex(got[1]) if got[1] is not None else got[0], 'ret': hex(ret), 'ret2': hex(ret2) if ret2 is not None else None,
                      'frameDepth': r['depth'], 'revertedAtDepth': r['rev'],
                      'amountRemainingLessFee': hex(r['up'][12]) if r.get('up') and len(r['up']) > 12 and r['up'][6] == 0x4cb1 else None,
                      'sqrtPriceA': hex(r['up'][5]) if r.get('up') and len(r['up']) > 12 and r['up'][6] == 0x4cb1 else None}
    if pred != 'same':
        why = downstream(pc, r, true, got, KN[kind])
        cls = ('b-reverted-frame' if r['rev'] >= 0 else (why or 'value-used'))
        ke = (pc, KN[kind], cls, 'changed' if changed else 'unchanged', hex(ret), hex(ret2) if ret2 is not None else None)
        expl[ke] += 1
        if ke not in explex: explex[ke] = {'block': bn, 'idx': idx, 'd': hex(d), 'true': hex(true[1]) if true[1] is not None else None, 'faulty': hex(got[1]) if got[1] is not None else got[0]}
    if pred != 'same' and not changed and r['rev'] < 0 and downstream(pc, r, true, got, KN[kind]) is None:
        unexplained.append({'block': bn, 'pc': pc, 'idx': idx, 'kind': KN[kind], 'pred': pred, 'rev': r['rev'], 'depth': r['depth'], 'ret': hex(ret), 'ret2': hex(ret2) if ret2 is not None else None,
                            'a': hex(a), 'b': hex(b), 'd': hex(d), 'true': hex(true[1]) if true[1] is not None else None, 'faulty': hex(got[1]) if got[1] is not None else None})
    if (bn, pc, idx) not in seen_exec:
        seen_exec.add((bn, pc, idx))
        if pc == 22892:
            v = (d & -d).bit_length() - 1; v2hist[v] += 1; parity['odd' if d & 1 else 'even'] += 1
        callers[(pc, hex(ret), hex(ret2) if ret2 is not None else None, revd)] += 1
# executions that were recorded and not planted (cap, or record-only blocks): class from the recorded operands only
def classify(pc, r, kind):
    pred, true, got = predict(pc, r['stack'], kind)
    d = operands(pc, r['stack'])[2]
    if pred == 'same': return 'a-same-result-' + ('odd-denominator' if d & 1 else 'even-denominator')
    if r['rev'] >= 0: return 'b-reverted-frame'
    return downstream(pc, r, true, got, KN[kind]) or ('mulDiv-reverts' if pred == 'revert' else 'value-used')
STD = {22892: (0, 1, 2, 3), 22921: (0, 1), 23678: (0,)}
REJ = ('value-used', 'gas-path', 'mulDiv-reverts'); ACC = ('a-same', 'c1-', 'c2-')
pred_only = collections.Counter(); pb_pred = collections.defaultdict(lambda: collections.defaultdict(set)); unplanted_blocks = set()
for (bn, pc, idx), r in recs.items():
    if (bn, pc, idx) in planted_execs: continue
    unplanted_blocks.add(bn)
    for kind in STD[pc]:
        c = classify(pc, r, kind); pred_only[(pc, KN[kind], c)] += 1
        pb_pred[(pc, KN[kind])][bn].add('reject' if c.startswith(REJ) else ('accept' if c.startswith(ACC) else 'reverted'))
def blockpred(v):
    o = collections.Counter()
    for bn, st in v.items(): o['a rejected plant is certain' if 'reject' in st else ('every plant is accepted' if st == {'accept'} else 'only frames that revert decide')] += 1
    return dict(o)
out = {'files': nfiles, 'blocks': len(blocks),
       'recordOnly': {'blocksWithUnplantedExecutions': len(unplanted_blocks), 'classOfUnplantedExecutions': [{'pc': k[0], 'kind': k[1], 'class': k[2], 'n': n} for k, n in sorted(pred_only.items())],
                      'perBlockPrediction': {'%d:%s' % k: blockpred(v) for k, v in sorted(pb_pred.items())},
                      'note': 'per block prediction covers blocks that hold at least one unplanted execution of the site; planted executions of the same block are not mixed in'}, 'controlFailed': sorted(b for b, v in blocks.items() if not v['ok']), 'blocksWithWide': {str(pc): sum(1 for v in blocks.values() if v['sites'][i] > 0) for i, pc in enumerate((22892, 22921, 23678))},
       'wideExecutions': {str(pc): sum(v['sites'][i] for v in blocks.values()) for i, pc in enumerate((22892, 22921, 23678))},
       'plantedReplays': len(plants) - SYN[0], 'bit0At22892CopiedFromPlusOrMinus1': SYN[0], 'copyRuleCheckedAgainstDirectBit0': SYN[1], 'copyRuleWrong': SYN[2],
       'executionsRecorded': len(recs), 'executionsPlanted': len(planted_execs), 'executionsBeyondTheCapNotPlanted': len(recs) - len(planted_execs),
       'blocksWithUnplantedExecutions': len({k[0] for k in recs if k not in planted_execs}),
       'plantsThatDidNotFireOnce': bad_fired,
       'table': [{'pc': k[0], 'kind': k[1], 'model': k[2], 'frame': k[3], 'validator': k[4], 'n': n} for k, n in sorted(tab.items())],
       'observed': [{'pc': k[0], 'kind': k[1], 'model': k[2], 'frame': k[3], 'observed': k[4], 'example': v} for k, v in sorted(ex.items())],
       'perBlockFullyPlanted': {'%d:%s' % k: (lambda vv: {'blocks': len(vv), 'blocksWithARejectedPlant': sum(1 for x in vv.values() if x[1] > 0), 'blocksWhereEveryPlantPasses': sum(1 for x in vv.values() if x[1] == 0)})(
                                    {bn: x for bn, x in v.items() if x[0] == blocks[bn]['sites'][(22892, 22921, 23678).index(k[0])]}) for k, v in sorted(perblock.items())},
       'perBlock': {'%d:%s' % k: {'blocks': len(v), 'blocksWithARejectedPlant': sum(1 for x in v.values() if x[1] > 0), 'blocksWhereEveryPlantPasses': sum(1 for x in v.values() if x[1] == 0),
                                  'executions': sum(x[0] for x in v.values()), 'rejected': sum(x[1] for x in v.values())} for k, v in sorted(perblock.items())},
       'modelSameButValidatorChanged': len(samechanged), 'modelSameButValidatorChangedExamples': samechanged[:20],
       'liveChangedResultNotExplainedButValidatorUnchanged': len(unexplained),
       'explained': [{'pc': k[0], 'kind': k[1], 'class': k[2], 'validator': k[3], 'ret': k[4], 'ret2': k[5], 'n': n, 'example': explex[k]} for k, n in sorted(expl.items())],
       'observedCounts': [{'pc': k[0], 'kind': k[1], 'model': k[2], 'frame': k[3], 'observed': k[4], 'n': n} for k, n in sorted(obscount.items())],
       'unexplainedByClass': collections.Counter('%d %s %s %s ret=%s ret2=%s' % (u['pc'], u['kind'], u['pred'], 'reverted-frame' if u['rev'] >= 0 else 'live', u['ret'], u['ret2']) for u in unexplained),
       'unexplainedExamples': unexplained[:400],
       'v2OfDenominatorAt22892': {str(k): v for k, v in sorted(v2hist.items())}, 'parityAt22892': parity,
       'callers': [{'pc': k[0], 'ret': k[1], 'ret2': k[2], 'frame': k[3], 'n': n} for k, n in callers.most_common()],
       'classCounts': [{'pc': k[0], 'kind': k[1], 'class': k[2], 'observed': k[3], 'n': n} for k, n in sorted(kinds1.items())],
       'singleExecutionExamples': [single[k] for k in sorted(single)],
       'invertPlant': INV}
json.dump(out, open(sys.argv[1], 'w'), indent=1)
lt = collections.Counter()
for (ad, pc, ca, cb, cn), n in lit.items(): lt[(ca, cb, cn)] += n
json.dump({'wideMulmodByOperandClass(a,b,n)': {'%s%s%s' % k: n for k, n in sorted(lt.items())}, 'sites': [{'addr': k[0], 'pc': k[1], 'ca': k[2], 'cb': k[3], 'cn': k[4], 'n': n, 'ex': litex[k]} for k, n in lit.most_common()]}, open(sys.argv[1].replace('.json', '-lit.json'), 'w'))
json.dump(H, open(sys.argv[1].replace('.json', '-headers.json'), 'w'))
print(json.dumps({k: out[k] for k in ('blocks', 'controlFailed', 'blocksWithWide', 'wideExecutions', 'plantedReplays', 'bit0At22892CopiedFromPlusOrMinus1', 'copyRuleCheckedAgainstDirectBit0', 'copyRuleWrong', 'executionsRecorded', 'executionsPlanted', 'executionsBeyondTheCapNotPlanted', 'plantsThatDidNotFireOnce', 'modelSameButValidatorChanged', 'liveChangedResultNotExplainedButValidatorUnchanged', 'parityAt22892')}))
for r in out['explained']: print({k: v for k, v in r.items() if k != 'example'})
print(json.dumps(out['perBlock']))
for k, v in out['unexplainedByClass'].most_common(40): print(v, k)
