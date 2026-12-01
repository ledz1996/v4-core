"""Regenerate the 185,529 battery operands (battery.py seed 20261124, targeted.py seed 681) and write them as text,
one vector per line: OP a b c (hex words), plus the expected word from Python integers for the arithmetic opcodes.
usage: dump_battery.py <vectors.txt> <expected.txt>"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../../tools/opdiff'))
import battery, targeted
from evm import MASK
ARITH = {'MULMOD', 'ADDMOD', 'DIV', 'SDIV', 'MOD', 'SMOD', 'MUL', 'MULDIV512', 'DIVUP'}
V = battery.vectors() + targeted.vectors()
n = 0
with open(sys.argv[1], 'w') as f, open(sys.argv[2], 'w') as g:
    for op, a, b, c in V:
        f.write(f'{op} {a:x} {b:x} {c:x}\n')
        if op in ARITH:
            g.write(f'{battery.reference(op, a, b, c, b""):#x}\n'); n += 1
        else:
            g.write('-\n')
print(len(V), 'vectors,', n, 'arithmetic')
