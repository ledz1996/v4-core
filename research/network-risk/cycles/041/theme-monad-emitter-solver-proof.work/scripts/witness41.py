"""Cycle 41. Planted faults, second and third leg. For each fault of prove41.FAULTS:
 1. z3 has already answered sat on the faulted stream with a witness (out/t1-faults.json, helpers uninterpreted).
 2. The faulted stream's z3 terms (helpers as mathematics) are compared with this machine's processor running the
    unchanged stream, on the z3 witness as record 0 and on directed operand classes: the fault must show on real operands.
 3. The first operand set on which it shows is run through the cycle 40 x86 model (mchain40.run_block: the emitted block
    with the same text fault, real helper text of the package, compared with pyevm.py on the block's bytecode), with
    the fault (must differ) and without it (must not).
usage: python3 -I witness41.py <dump.json> <t1-faults.json> <out.json> <nruns> <seed> [fault ...]"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prove41 as P41, nat41 as N
D = json.load(open(sys.argv[1])); T1 = json.load(open(sys.argv[2])); outf = sys.argv[3]; n = int(sys.argv[4]); seed = int(sys.argv[5])
names = sys.argv[6:] or list(P41.FAULTS)
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
blocks = sorted({P41.FAULTS[f][0] for f in names})
exe = N.build(D, blocks, os.path.join(W, 'build', 'natw'))
import mchain40 as MC
M = (1 << 256) - 1
out = json.load(open(outf)) if os.path.exists(outf) else {}
PB = {}
_st = MC.allocdrv.seqtext
OCC = [None]
import re
def model_form(line):
    """The same instruction in the text form of the cycle 40 model: ymm memory operands carry YMMWORD PTR."""
    mn = line.split(' ')[0]
    if mn.startswith('v') and 'ymm' in line and mn not in ('vmovd', 'vmovq', 'vpinsrq', 'vinserti128'): line = line.replace('QWORD PTR', 'YMMWORD PTR')
    return line
def seqtext(sq):
    tx = _st(sq)
    if OCC[0]:
        for old, new, occ in OCC[0]:
            mj = re.match(r'^(j\w+) L\d+$', old)
            if mj:
                # a jump to a local label: the model text holds the resolved address (0x1000 + 4*index)
                new_mn = new.split(' ')[0]
                tx, k = re.subn(r'(\t)%s (0x1[0-9a-f]{3}\n)' % mj.group(1), lambda m: m.group(1) + new_mn + ' ' + m.group(2), tx, count=1); MC.FAULTHITS[0] += k; continue
            old = model_form(old); new = model_form(new)
            parts = tx.split(old)
            if len(parts) == 1: continue
            if occ is None: tx = new.join(parts); MC.FAULTHITS[0] += len(parts) - 1
            elif occ < len(parts) - 1:
                tx = old.join(parts[:occ + 1]) + new + old.join(parts[occ + 1:]); MC.FAULTHITS[0] += 1
    return tx
MC.allocdrv.seqtext = seqtext
RETADDR = {'0x5860': (-7, 0x5a34), '0x5881': (-5, 0x5a34), '0x5a34': (-6, 0x5079)}

def model_run(b, words, sv, fault):
    """cycle 40 model on one block. words: {index: word}. -> (successor, bad list)"""
    if b not in PB: PB[b] = MC.prepare(int(b, 16), os.path.join(W, 'out', 'model', 'tables.json'))
    P = PB[b]; lo = P['e']['min']; top = P['e']['top']
    words = dict(words)
    if b in RETADDR: words[RETADDR[b][0]] = RETADDR[b][1]      # a valid JUMPDEST, so that the model compares the exit words
    stack = [words.get(ix, 0) for ix in range(lo, top + 1)]
    store = {}
    if b == '0x2907': store[(words[-1] + 1) & M] = sv
    if b == '0x28f2': store[(words[-1] + 2) & M] = sv
    if b == '0x27cf': store[(words[-10] + 3) & M] = sv
    OCC[0] = list(fault) if fault else None
    MC.FAULTHITS[0] = 0; MC.RUN['fault'] = None
    rnd = random.Random(41)
    try:
        succ, new, bad = MC.run_block(P, stack, rnd, store)
    except Exception as e:
        return 'exception', [str(e)[:200]], MC.FAULTHITS[0]
    return (hex(succ) if isinstance(succ, int) else succ), [list(map(str, x)) for x in bad[:4]], MC.FAULTHITS[0]

for f in names:
    b, fault = P41.FAULTS[f]; t1 = T1.get(f, {})
    wit = None
    for p in t1.get('paths', []):
        if 'witness' in p: wit = p; break
    first = None
    if wit:
        first = {'words': {int(k): int(v, 16) for k, v in wit['witness'].items()}, 'sv': int(wit['witnessStore'][0][1], 16) if wit.get('witnessStore') else None}
    st = N.run_block(D, b, exe, os.path.join(W, 'out', 'native'), n, seed, fault=fault, first=first, tagx='-' + f)
    rec = {'block': b, 'z3': t1.get('verdict'), 'z3Paths': [(p['exit'], p['result'], p.get('failed')) for p in t1.get('paths', [])], 'z3Witness': wit['witness'] if wit else None,
           'nativeRuns': n, 'seed': seed, 'runsThatShowTheFault': st['mismatchRuns'], 'perClass': st['classes'],
           'z3WitnessShowsOnRealOperands': any(e['run'] == 0 for e in st['examples']), 'inSha256': st['inSha256'], 'outSha256': st['outSha256']}
    rec['runsWithALiveDifference'] = st.get('semanticMismatchRuns', 0); rec['confirmed'] = False; rec['modelTries'] = 0
    for ex in st.get('semantic', []):
        words = {int(k): int(v, 16) for k, v in ex['window'].items()}; sv = int(ex['sv'], 16)
        s1, bad1, hits = model_run(b, words, sv, fault); s0, bad0, _ = model_run(b, words, sv, None); rec['modelTries'] += 1
        ok = (bool(bad1) or s1 != s0) and not bad0 and hits >= 1
        if ok or rec['modelTries'] == 1:
            wd = dict(words)
            if b in RETADDR: wd[RETADDR[b][0]] = RETADDR[b][1]
            rec['operands'] = {'run': ex['run'], 'class': ex['class'], 'words': {k: hex(v) for k, v in wd.items() if D[b]['e']['min'] <= k <= D[b]['e']['top']}, 'sloadValue': ex['sv'], 'differs': ex['bad'][:3]}
            rec['cycle40Model'] = {'withFault': {'successor': s1, 'differsFromPyevm': bad1, 'textHits': hits}, 'withoutFault': {'successor': s0, 'differsFromPyevm': bad0}}
        if ok: rec['confirmed'] = True; break
    out[f] = rec; json.dump(out, open(outf, 'w'), indent=1)
    print(f, b, 'z3', rec['z3'], 'native shows', rec['runsThatShowTheFault'], '/', n, 'live', rec['runsWithALiveDifference'], 'z3 witness real', rec['z3WitnessShowsOnRealOperands'], 'model tries', rec['modelTries'], 'hits', rec.get('cycle40Model', {}).get('withFault', {}).get('textHits'), 'confirmed', rec['confirmed'], flush=True)
