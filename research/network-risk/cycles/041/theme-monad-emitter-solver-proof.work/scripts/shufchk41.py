"""Cycle 41. The vpermq and vpshufb terms that mem41.py adds, against this machine's CPU (build/shuf/shuf-out.txt from
build/shuf/shuf.c), plus the byte order of a 256 bit store into the memory array and an EVM MLOAD of the same bytes.
Also proves with z3 that vpermq 0x1b followed by vpshufb with the read-only mask is the full byte reversal for all inputs.
usage: python3 -I shufchk41.py <shuf-out.txt> <out.json>"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import z3, x86z3 as X, ufs as UF, mem41 as M
MASK = bytes([7, 6, 5, 4, 3, 2, 1, 0, 15, 14, 13, 12, 11, 10, 9, 8] * 2)
rod = {0x60 + i: MASK[i] for i in range(32)}
def term(v):
    shared = {'mem': z3.Array('mem', z3.BitVecSort(64), z3.BitVecSort(8)), 'cd': z3.Array('cd', z3.BitVecSort(64), z3.BitVecSort(8)),
              'cdsize': z3.BitVec('cds', 32), 'caller': z3.BitVec('caller', 160)}
    st = M.MState('s', UF.UFs('concrete'), rod, lambda off: z3.BitVecVal(0, 64), shared)
    st.y[15] = v
    for l in ('vpermq ymm0,ymm15,0x1b', 'vpshufb ymm0,ymm0,QWORD PTR [0x700000060]'):
        k, mn, ops = X.parse_line(l); M.step(st, mn, ops)
    return st.y[0]
n = bad = 0
for line in open(sys.argv[1]):
    a, b = line.split(); ib = bytes.fromhex(a); ob = bytes.fromhex(b)
    v = z3.BitVecVal(int.from_bytes(ib, 'little'), 256)
    r = z3.simplify(term(v)).as_long().to_bytes(32, 'little')
    n += 1; bad += r != ob
x = z3.BitVec('x', 256); rev = z3.Concat(*[z3.Extract(8 * k + 7, 8 * k, x) for k in range(32)])
s = z3.Solver(); s.add(term(x) != rev); proof = str(s.check())
# store of the reversed word at offset o, then an EVM MLOAD at o, gives the word back (the convention both sides share)
o = z3.BitVec('o', 64); arr = M.store_le(z3.Array('m', z3.BitVecSort(64), z3.BitVecSort(8)), o, term(x))
ml = z3.Concat(*[z3.Select(arr, o + z3.BitVecVal(k, 64)) for k in range(32)])
s2 = z3.Solver(); s2.add(ml != x); rt = str(s2.check())
out = {'cpuRecords': n, 'mismatches': bad, 'fullByteReversalForAllInputs': proof, 'storeThenMloadIsIdentity': rt, 'z3': z3.get_version_string()}
json.dump(out, open(sys.argv[2], 'w'), indent=1); print(out)
