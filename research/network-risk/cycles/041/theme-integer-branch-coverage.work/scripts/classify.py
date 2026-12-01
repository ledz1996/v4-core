"""Sort every arm or carry polarity that out/newcov.json lists as never taken (old battery and new vectors together)
into classes, by rules read from the library source and from src/:
  beyond-shape : quotient digit j > 6 - n. Every MULMOD that src/ can form has a product below 2^384 (one factor is
                 below 2^160 or 2^128 or the other is a fee below 2^20; src/libraries/SqrtPriceMath.sol:47,71,97,105,208,250,
                 src/libraries/Position.sol:94, src/libraries/SwapMath.sol:65,74,104), so the trimmed dividend has at most
                 6 limbs and the Knuth loop index runs j <= 6 - n. Every DIV has a 4 limb dividend, j <= 4 - n.
  structural   : the outcome cannot occur for any input by the library's own code (rule named per item).
  z3           : the outcome is excluded by out/z3-addback.json (last-limb carry of the Knuth add-back is always 1).
  open         : inside the shapes, neither taken nor excluded.
usage: classify.py <newcov.json> <out.json>"""
import sys, json
d = json.load(open(sys.argv[1])); out = {}
def rule(lib, x):
    n, ctx, o, t, f = x['n'], x['ctx'], x['outcome'], x['text'], x['func']
    j, i = ctx // 10, ctx % 10
    if n >= 2 and j > 6 - n and f not in ('udivrem',) and not t.startswith(('if BITS', 'if LIMBS')):
        return 'beyond-shape', f'digit j={j} > 6-n={6-n}'
    if lib.startswith('u256'):
        if f == 'subMulTo' and 'Sub64(x[i], borrow, 0)' in t and i == 0 and o == 1:
            return 'structural', 'borrow is 0 on entry to limb 0 (uint256.go:455-458), x[0]-0 cannot borrow'
        if f == 'addTo' and i == n - 1 and o == 0:
            return 'z3', 'carry out of the last limb of the add-back is 1 (z3-addback.json, n=2,3,4)'
        if f == 'Reciprocal' and 'm[3] == 0' in t:
            return 'structural', 'MulMod calls Reciprocal only when m[3] != 0 (uint256.go MulMod)'
        if f == 'udivrem' and 'dLen == 1' in t:
            return 'structural', 'n is dLen in the key, so the test is fixed by the key'
        if f == 'udivrem' and 'uLen < dLen' in t:
            return 'structural', 'Div, Mod and MulMod return before udivrem when x < y or the product fits one Int'
        if f == 'udivrem' and 'u[i] != 0' in t and n == 4:
            return 'structural', 'udivrem with a 4 limb divisor is reached only from Div/Mod with x >= y, so u[3] != 0'
        if f == 'AddMod' and 'z == m' in t:
            return 'structural-driver', 'alias arm; go-ethereum calls z.AddMod(&x,&y,z) so live geth-family nodes take it; ADDMOD is not used by src/'
    if lib.startswith('monad'):
        if 'carry out of limb j of the add back' in t and i == n - 1 and o == 0:
            return 'z3', 'carry out of the last limb of the add-back is 1 (z3-addback.json, n=2,3,4)'
        if 'borrow out of limb j of u -= q_hat * v is 2' in t and i == 0 and o == 1:
            return 'structural', 'at limb 0 k = 0, so t = u[ix] - lo(q_hat*v[0]) > -2^64 and t >> 64 is 0 or -1, never -2 (uint256.hpp:780-785)'
        if f == 'udivrem' and ('m == 1' in t or 'n == 1' in t):
            return 'structural', 'n is the divisor word count in the key, so the test is fixed by the key'
    if lib.startswith('ruint'):
        if t.startswith(('if BITS', 'if LIMBS')) or 'is_zero()' in t or 'is_empty()' in t:
            return 'structural', 'constant generic test or zero guard that the EVM instruction handles before the call'
        if f == 'carrying_add_n' and i == n - 1 and o == 0 and n >= 2:
            return 'z3', 'carry out of the last limb of the add-back is 1 (z3-addback.json, n=2,3,4), if this site is the add-back'
    return 'open', ''
for lib, v in d.items():
    rows = []
    for x in v['neverTakenList']:
        c, why = rule(lib, x); rows.append({**x, 'class': c, 'why': why})
    cnt = {}
    for r in rows: cnt[r['class']] = cnt.get(r['class'], 0) + 1
    out[lib] = {'neverTaken': len(rows), 'byClass': cnt, 'open': [r for r in rows if r['class'] == 'open'], 'rows': rows}
    print(lib, len(rows), cnt)
json.dump(out, open(sys.argv[2], 'w'), indent=1)
