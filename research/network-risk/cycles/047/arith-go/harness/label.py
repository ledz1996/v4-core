# Labelling and selection.
#  - turns z3 Knuth models (results/z3_knuth_*.jsonl) into probe calls (plus perturbations of the free low bits)
#  - runs every candidate through: mini-EVM/exact integers (specification S1), srcspec (S2), Go model bor-v132
#    (uint256 v1.3.2 + bor memo) and Go model libevm-v124 (uint256 v1.2.4), with per-opcode branch tags
#  - selects cases so that every (model, opcode, pc, branch tag) key gets K cases (more for the rare branches)
# usage: python3 label.py <seed> <candidates.jsonl> <out cases.jsonl> <coverage.json>
import sys, os, json, random, glob, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe, evm, srcspec as S, u256go as G

SEED = int(sys.argv[1]); CAND = sys.argv[2]; OUT = sys.argv[3]; COV = sys.argv[4]
rnd = random.Random(SEED)
HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, '..', 'results')
M256 = (1 << 256) - 1
Q96 = 1 << 96
U160 = (1 << 160) - 1
RARE = ('add_back', 'overflow_qhat_max', 'final_sub_x2', 'final_sub_x3', 'negative_add_m', 'Reciprocal.pow2', 'r1_saturate',
        'r2_saturate', 'yh_min', 'final_decrement', 'p_neg_double', 'qhat_dec', 'both_borrows', 'memo_hit', 'memo_miss', 'fix_up')
SENSITIVE = {'DIV', 'MOD', 'SDIV', 'SMOD', 'MULMOD', 'MUL', 'SAR', 'BYTE'}


def parse(c):
    out = []
    for a in c['args']:
        if isinstance(a, bool):
            out.append(a)
        elif isinstance(a, list):
            out.append([int(x) for x in a])
        else:
            out.append(int(a))
    return out


def z3_cases():
    cases = []
    stats = {}
    for fn in sorted(glob.glob(os.path.join(RES, 'z3_knuth_*.jsonl'))):
        for line in open(fn):
            r = json.loads(line)
            key = '%s/n%d/%s' % (r.get('form'), r.get('n'), r.get('pred'))
            st = stats.setdefault(key, {'sat': 0, 'unsat': 0, 'unknown': 0, 'error': 0})
            if 'error' in r:
                st['error'] += 1; continue
            st[r['z3']] = st.get(r['z3'], 0) + 1
            if r['z3'] != 'sat':
                continue
            n, s, top, form, pred = r['n'], r['s'], r['ulen'], r['form'], r['pred']
            d = int(r['d'])
            want = ['knuth%d.%s' % (n, 'qhat_dec' if pred.startswith('dec') else 'qhat_keep'),
                    'knuth%d.%s' % (n, 'add_back' if pred.endswith('_back') and not pred.endswith('noback') else 'no_add_back')]
            meta = {'z3': {'form': form, 'n': n, 's': s, 'top': top, 'pred': pred, 'secs': r['secs'], 'seed': r['seed'], 'hints': r.get('hints')},
                    'want': want}
            free = max(0, 64 * (top - n) - s - 2)          # bits of the numerator below the window

            def pert(x, lowzero=0):
                outs = [x]
                if free > lowzero + 4:
                    for _ in range(3):
                        outs.append(x ^ (rnd.getrandbits(free - lowzero) << lowzero))
                return outs
            def mk(fn_, args, note=''):
                cases.append({'fn': fn_, 'args': [a if isinstance(a, bool) else str(a) for a in args], 'gen': 'A.z3.knuth.%s' % form,
                              'note': 'z3 %s n=%d s=%d top=%d %s' % (pred, n, s, top, note), 'meta': meta})
            if form == 'DIV_free':
                for x in pert(int(r['x'])):
                    mk('divRoundingUp', [x, d])
            elif form == 'DIV_amt96':
                amt = int(r['amt'])
                for x in pert(amt << 96, 96):
                    mk('divRoundingUp', [x, d])
                mk('getNextSqrtPriceFromAmount1RoundingDown', [U160, d, amt, False], 'caller')
                mk('getNextSqrtPriceFromAmount1RoundingDown', [1, d, amt, True], 'caller')
            elif form == 'DIV_n1':
                mk('divRoundingUp', [int(r['L']) << 96, d])
            elif form == 'DIV_fee128':
                mk('simpleMulDiv', [int(r['fee']), 1 << 128, d])
                mk('simpleMulDiv', [int(r['fee']) | (rnd.getrandbits(100) << 128), 1 << 128, d], 'dirty high fee bits')
            elif form == 'MM_F5':
                amt = int(r['amt'])
                for a in pert(amt):
                    mk('mulDivRoundingUp', [a, Q96, d]); mk('mulDiv', [a, Q96, d])
                mk('getNextSqrtPriceFromAmount1RoundingDown', [U160, d, amt, False], 'caller')
                mk('getNextSqrtPriceFromAmount1RoundingDown', [1, d, amt, True], 'caller')
            elif form == 'MM_F1':
                L, b = int(r['L']), int(r['b'])
                mk('getAmount0Delta', [d - b, d, L, True], 'caller'); mk('getAmount0Delta', [d - b, d, L, False], 'caller')
                mk('mulDivRoundingUp', [L << 96, b, d])
            elif form == 'MM_F4':
                L, P, amount = int(r['L']), int(r['P']), int(r['amount'])
                mk('getNextSqrtPriceFromAmount0RoundingUp', [P, L, amount, True], 'caller')
                mk('mulDivRoundingUp', [L << 96, P, d])
    return cases, stats


KEEP_ALWAYS = ('A.z3', 'J.', 'C.z3', 'G.z3', 'G.flip.misaligned', 'S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7')
CAPPED = {'D.swapstep.memo': 120, 'D.next0.memo': 80, 'B.F4.pow2': 70, 'E.tickscan': 400, 'G.flip.sweep': 512, 'H.msb.pow2': 256,
          'H.lsb.pow2': 256, 'E.spacingscan': 200}
BACKGROUND = 12            # random background kept per generator regardless of coverage


def main():
    ex = evm.ExactOps()
    models = [evm.GoOps('v132', 'bor'), evm.GoOps('v124', 'geth')]
    plain = evm.GoOps('v132', 'geth')
    zc, zstats = z3_cases()
    cands = zc
    for extra in sys.argv[5:]:
        cands += [json.loads(l) for l in open(extra)]
    cands += [json.loads(l) for l in open(CAND)]
    notes = [c for c in cands if c.get('fn') is None]
    cands = [c for c in cands if c.get('fn') is not None]
    counts = {}
    kept = []
    per_gen = {}
    spec2_bad = []
    model_bad = []
    z3_confirm = {}
    global opstats
    opstats = {}
    t0 = time.time()
    seen = set()
    for idx, c in enumerate(cands):
        args = parse(c)
        sig = (c['fn'], json.dumps(c['args']))
        if sig in seen:
            continue
        seen.add(sig)
        try:
            kind, data = probe.model(c['fn'], args, ex)
        except Exception as e:
            model_bad.append({'case': c, 'where': 'exact', 'error': repr(e)[:200]}); continue
        s2 = S.spec(c['fn'], args) if not any(isinstance(a, list) for a in args) else None
        if s2 is not None:
            got = (kind, probe.decode(c['fn'], data)) if kind == 'return' else (kind, data)
            if got != s2:
                spec2_bad.append({'fn': c['fn'], 'args': c['args'], 'bytecode_exact': [kind, data], 'srcspec': [s2[0], str(s2[1])]})
        keys = set()
        tagsum = {}
        for mdl in models:
            tr = []
            try:
                k2, d2 = probe.model(c['fn'], args, mdl, trace=tr)
            except Exception as e:
                model_bad.append({'fn': c['fn'], 'args': c['args'], 'model': mdl.name, 'error': repr(e)[:200]}); continue
            if (k2, d2) != (kind, data):
                model_bad.append({'fn': c['fn'], 'args': c['args'], 'model': mdl.name, 'exact': [kind, data], 'model_out': [k2, d2]})
            ts = set()
            for (pc, name, ops_, r_, tags) in tr:
                if name in ('SHL', 'SHR', 'SAR', 'SIGNEXTEND', 'BYTE'):
                    opstats.setdefault(name, {}).setdefault(min(ops_[0], 1 << 16), 0)
                    opstats[name][min(ops_[0], 1 << 16)] += 1
                if name in ('SDIV', 'SMOD'):
                    for o_ in ops_:
                        v_ = o_ - (1 << 256) if o_ >> 255 else o_
                        opstats.setdefault(name + '.abs_max', {'max': 0})
                        opstats[name + '.abs_max']['max'] = max(opstats[name + '.abs_max']['max'], abs(v_))
                for t in tags:
                    keys.add((mdl.name, name, pc, t))
                    ts.add('%s@%d:%s' % (name, pc, t))
            tagsum[mdl.name] = ts
        if any('memo' in t for t in tagsum.get('go-bor-v132', ())):
            try:
                k3, d3 = probe.model(c['fn'], args, plain)
                if (k3, d3) != (kind, data):
                    model_bad.append({'fn': c['fn'], 'args': c['args'], 'model': plain.name, 'exact': [kind, data], 'model_out': [k3, d3]})
            except Exception as e:
                model_bad.append({'fn': c['fn'], 'args': c['args'], 'model': plain.name, 'error': repr(e)[:200]})
        # z3 confirmation: both wanted tags at the same opcode
        if 'meta' in c:
            want = c['meta']['want']
            ok = False
            byop = {}
            for t in tagsum.get('go-bor-v132', ()):
                op, tg = t.split(':', 1)
                byop.setdefault(op, set()).add(tg)
            ok = any(all(w in tg for w in want) for tg in byop.values())
            zk = '%s/n%d/%s' % (c['meta']['z3']['form'], c['meta']['z3']['n'], c['meta']['z3']['pred'])
            z = z3_confirm.setdefault(zk, {'calls': 0, 'confirmed_by_port': 0})
            z['calls'] += 1; z['confirmed_by_port'] += ok
            c['z3_confirmed'] = ok
        gen = c['gen']
        need = False
        for k in keys:
            lim = 16 if any(r in k[3] for r in RARE) else (8 if k[1] in SENSITIVE else 3)
            if counts.get(k, 0) < lim:
                need = True
        g = per_gen.get(gen, 0)
        always = gen.startswith(KEEP_ALWAYS)
        cap = CAPPED.get(gen)
        take = always or need or g < BACKGROUND or (cap is not None and g < cap)
        if cap is not None and g >= cap and not need:
            take = False
        if take:
            per_gen[gen] = g + 1
            for k in keys:
                counts[k] = counts.get(k, 0) + 1
            rec = {'id': len(kept), 'fn': c['fn'], 'args': c['args'], 'gen': gen, 'note': c.get('note', ''),
                   'expect': [kind, data], 'srcspec_checked': s2 is not None,
                   'tags_bor_v132': sorted(tagsum.get('go-bor-v132', ())), 'tags_v124': sorted(tagsum.get('go-geth-v124', ()))}
            if 'meta' in c:
                rec['z3'] = c['meta']['z3']; rec['z3_confirmed'] = c['z3_confirmed']
            kept.append(rec)
        if idx % 500 == 0:
            print('progress', idx, len(cands), 'kept', len(kept), round(time.time() - t0), 's', flush=True)
    with open(OUT, 'w') as f:
        for r in kept:
            f.write(json.dumps(r) + '\n')
    cov = {}
    for (m, op, pc, t), n in counts.items():
        cov.setdefault(m, {}).setdefault('%s@%d' % (op, pc), {})[t] = n
    first_operand_ranges = {}
    for k_, v_ in opstats.items():
        if k_.endswith('abs_max'):
            first_operand_ranges[k_] = v_['max']
        else:
            first_operand_ranges[k_] = {'distinct': len(v_), 'min': min(v_), 'max': max(v_), 'values': sorted(v_) if len(v_) <= 40 else 'all of %d..%d: %s' % (min(v_), max(v_), sorted(v_) == list(range(min(v_), max(v_) + 1)))}
    json.dump({'seed': SEED, 'first_operand_ranges_over_all_candidates': first_operand_ranges, 'candidates': len(cands), 'unique': len(seen), 'kept': len(kept), 'per_generator': per_gen,
               'z3_knuth_query_stats': zstats, 'z3_knuth_port_confirmation': z3_confirm, 'no_model_notes': notes,
               'srcspec_vs_bytecode_mismatches': spec2_bad, 'go_model_vs_exact_mismatches': model_bad, 'coverage': cov},
              open(COV, 'w'), indent=1)
    print(json.dumps({'candidates': len(cands), 'kept': len(kept), 'spec2_mismatch': len(spec2_bad), 'model_mismatch': len(model_bad)}))
    print(json.dumps(z3_confirm, indent=0))


main()
