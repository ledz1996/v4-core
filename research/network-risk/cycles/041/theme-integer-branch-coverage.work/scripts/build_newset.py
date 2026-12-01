"""Write the new vector file of this unit. Parts, in this order:
  1. every vector that caught a fault the old battery passed, or took an outcome the old battery never took, in any of
     the counting builds (assemble.py output),
  2. the first N tuples of each algebraic family D1 to D5 (gen_directed.py, seed 4104), taken family by family,
  3. source shapes with a chosen four limb denominator (gen_modulus_shape.py, seed 4103),
  4. four limb divisions that take the second correction of the two-by-one step (gen_2by1.py, seed 4106),
  5. random draws of pool parameters over every source site (gen_candidates.py, seed 4101).
Duplicates are dropped. Line format: OP a b c # source line and how the operands were built (hex words, a on top).
usage: build_newset.py <selected.txt> <out.txt> [per family]"""
import sys, os
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sel, out = sys.argv[1], sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 4000
seen = set(); lines = []
def add(l):
    k = tuple(l.split()[:4])
    if len(k) == 4 and k not in seen: seen.add(k); lines.append(l.rstrip('\n'))
for l in open(sel): add(l)
n_sel = len(lines)
fam = {}
for l in open(f'{W}/build/directed-4104.txt'):
    f = l.split('#')[1].split()[2] if '#' in l else '?'
    fam.setdefault(f, [])
    if len(fam[f]) < N: fam[f].append(l)
for f in sorted(fam):
    for l in fam[f]: add(l)
for name, cap in (('modshape-4103.txt', N), ('twobyone-4106.txt', N), ('cand-4101.txt', 2 * N)):
    for k, l in enumerate(open(f'{W}/build/{name}')):
        if k >= cap: break
        add(l)
open(out, 'w').write('\n'.join(lines) + '\n'); print(len(lines), 'vectors;', n_sel, 'selected by the fault search')
