"""Read a Go cover profile (mode count) and list the blocks with count zero inside the functions on the path of
MULMOD, ADDMOD, DIV, SDIV, MOD, SMOD and MUL. usage: gocover_blocks.py <pkg dir> <profile> [<other profile>]
With a second profile, also say for each zero block whether the second profile ran it."""
import sys, re, os
pkg, prof = sys.argv[1], sys.argv[2]
FUNCS = ['MulMod', 'umul', 'umulStep', 'umulHop', 'Reciprocal', 'reduce4', 'Mod', 'Div', 'SDiv', 'SMod', 'AddMod', 'AddOverflow', 'udivrem', 'udivremKnuth', 'udivremBy1',
         'udivrem2by1', 'reciprocal2by1', 'subMulTo', 'addTo', 'Mul', 'Sub', 'Neg', 'Sign', 'Lt', 'Gt', 'Eq', 'IsZero', 'IsUint64']
ranges = {}
for fn in ('uint256.go', 'mod.go', 'div.go'):
    lines = open(os.path.join(pkg, fn)).read().split('\n'); cur = None
    for n, l in enumerate(lines, 1):
        m = re.match(r'^func (\([a-z]+ \*?Int\) )?(\w+)\(', l)
        if m: cur = m.group(2); start = n
        if l == '}' and cur: ranges[(fn, cur)] = (start, n); cur = None
def load(p):
    d = {}
    for l in open(p).read().split('\n')[1:]:
        m = re.match(r'.*/(\w+\.go):(\d+)\.(\d+),(\d+)\.(\d+) (\d+) (\d+)', l)
        if m: k = (m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))); d[k] = d.get(k, 0) + int(m.group(7))
    return d
a = load(prof); b = load(sys.argv[3]) if len(sys.argv) > 3 else None
tot = zero = 0; rows = []
for k, c in sorted(a.items()):
    fn = next((f for (file, f), (s, e) in ranges.items() if file == k[0] and s <= k[1] <= e and f in FUNCS), None)
    if fn is None: continue
    tot += 1
    if c == 0:
        zero += 1; src = open(os.path.join(pkg, k[0])).read().split('\n')[k[1] - 1].strip()[:70]
        rows.append(f"  {k[0]}:{k[1]}.{k[2]}-{k[3]}.{k[4]} {fn} count 0" + (f" (other profile: {b.get(k, 0)})" if b is not None else '') + f" | {src}")
print(f"{os.path.basename(prof)}: {tot} blocks in the named functions, {zero} with count zero")
print('\n'.join(rows))
