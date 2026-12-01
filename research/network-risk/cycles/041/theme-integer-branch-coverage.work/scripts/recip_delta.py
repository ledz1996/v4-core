"""For every fault in holiman/uint256's Reciprocal that a vector file passed, measure how far the faulty reciprocal mu'
is from the clean mu over a list of moduli: delta = mu' - mu (320 bit integers). reduce4 turns an error in mu into an
error of at most ceil(q1 * |delta| / 2^320) in its quotient estimate, where q1 = floor(x / 2^192) and x is the 512 bit
product; one too large is repaired by its add-back and any amount too small by its final subtraction loop. Every
product the source can form is below 2^384 (one factor is below 2^160 or below 2^128), so q1 < 2^192 and a fault whose
delta never exceeds 2^128 cannot change a MULMOD word on a source shape. usage: recip_delta.py <lib> <mut.json> <moduli vectors.txt> <out.json>"""
import sys, os, json, subprocess, tempfile, concurrent.futures as cf
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate
lib, mutf, vecf, out = sys.argv[1:5]
mods = sorted({int(l.split()[3], 16) for l in open(vecf) if l.startswith('MULMOD') and int(l.split()[3], 16) >> 192})
tmp = tempfile.mkdtemp(dir=f'{W}/build/mtmp'); inp = os.path.join(tmp, 'm.txt')
open(inp, 'w').write(''.join(f'RECIP 0 0 {m:x}\n' for m in mods))
def recips(fault=None):
    res = os.path.join(tmp, f"r{'-'.join(map(str, fault)) if fault else 'clean'}.txt")
    cmd = [mutate.binary(lib), '-in', inp, '-res', res] + (['-fault', f'{fault[0]}:{fault[3]}:{fault[1]}:{fault[2]}'] if fault else [])
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0: return None
    r = [int(x, 16) for x in open(res).read().split()]; os.remove(res); return r
clean = recips()
# the clean reciprocal against its definition, so that delta is measured from a checked value
exact = sum(1 for m, mu in zip(mods, clean) if mu == (1 << 512) // m); near = sum(1 for m, mu in zip(mods, clean) if abs(mu - (1 << 512) // m) <= 1)
surv = [r for r in json.load(open(mutf))['records'] if not r['caught'] and r['func'] == 'Reciprocal']
def one(r):
    got = recips((r['site'], r['n'], r['i'], r['force']))
    if got is None: return {**{q: r[q] for q in ('site', 'n', 'i', 'force', 'where', 'text', 'taken')}, 'moduli': len(mods), 'withinBound': False, 'note': 'the faulty Reciprocal did not end on some modulus'}
    d = [g - c for g, c in zip(got, clean)]
    pos = max(d); neg = min(d); k = d.index(pos) if pos > -neg else d.index(neg)
    return {**{q: r[q] for q in ('site', 'n', 'i', 'force', 'where', 'text', 'taken')}, 'moduli': len(mods), 'changed': sum(1 for x in d if x), 'maxDeltaBits': pos.bit_length(), 'minDeltaBits': -((-neg).bit_length()),
            'maxDelta': hex(pos), 'minDelta': hex(neg) if neg >= 0 else '-' + hex(-neg), 'worstModulus': hex(mods[k]), 'withinBound': pos <= (1 << 128)}
with cf.ThreadPoolExecutor(3) as ex: recs = list(ex.map(one, surv))
os.remove(inp); os.rmdir(tmp)
json.dump({'lib': lib, 'moduli': len(mods), 'cleanEqualsFloor2^512/m': exact, 'cleanWithinOneOfFloor': near, 'faults': len(recs), 'withinBound': sum(r['withinBound'] for r in recs), 'records': recs}, open(out, 'w'), indent=1)
print(f"{lib}: {len(mods)} moduli; clean mu equals floor(2^512/m) on {exact}, within one on {near}; {len(recs)} passed Reciprocal faults, {sum(r['withinBound'] for r in recs)} with delta <= 2^128 on every modulus")
