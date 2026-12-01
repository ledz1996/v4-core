"""Expected word of each vector line by Python integers (the reference functions of tools/opdiff/evm.py and battery.py).
usage: expect.py <vectors.txt> <expected.txt>"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../../tools/opdiff'))
import battery
ARITH = {'MULMOD', 'ADDMOD', 'DIV', 'SDIV', 'MOD', 'SMOD', 'MUL', 'MULDIV512', 'DIVUP'}
with open(sys.argv[1]) as f, open(sys.argv[2], 'w') as g:
    for l in f:
        p = l.split()
        if len(p) >= 4 and p[0] in ARITH: g.write(f'{battery.reference(p[0], int(p[1], 16), int(p[2], 16), int(p[3], 16), b""):#x}\n')
        else: g.write('-\n')
