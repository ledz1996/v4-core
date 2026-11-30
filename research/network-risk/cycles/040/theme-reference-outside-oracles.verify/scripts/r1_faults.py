"""Measures the R1 library route: faults planted in memory in the battery's reference
functions (evm.REF, which battery.reference uses); the comparison with the outside
library must then report mismatches. Usage: python3 r1_faults.py <library binary> <out.json>"""
import sys, os, json, subprocess
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', 'tools', 'opdiff')
sys.path.insert(0, T)
import battery, targeted, evm
M = evm.MASK; S = evm.SIGN; sg = evm.s
FAULTS = {
 'SGT unsigned': ('SGT', lambda a, b, c: int(a > b)),
 'SIGNEXTEND index 2 or 15 unchanged when higher bits are set': ('SIGNEXTEND', lambda a, b, c: b if (a in (2, 15) and (b >> (8 * a + 7)) & 1 and b >> (8 * a + 8)) else evm.ref_signextend(a, b)),
 'SAR by exactly 256 of a negative word gives 0': ('SAR', lambda a, b, c: 0 if a == 256 else evm.ref_sar(a, b)),
 'MULMOD wrong when the modulus has the top bit set and the product is below it': ('MULMOD', lambda a, b, c: ((a * b) % c if c else 0) ^ (1 if c >> 255 and 0 < a * b < c else 0)),
 'ADDMOD wrong when the sum is exactly 2^256': ('ADDMOD', lambda a, b, c: ((a + b) % c if c else 0) if a + b != 1 << 256 else 0),
 'SDIV of -2^255 by -1 gives 0': ('SDIV', lambda a, b, c: 0 if (a == S and b == M) else evm.ref_sdiv(a, b)),
 'EXP ignores exponent bits above 64': ('EXP', lambda a, b, c: pow(a, b & ((1 << 64) - 1), 1 << 256)),
 'DIV wrong for a 2 limb divisor with a zero low limb': ('DIV', lambda a, b, c: (a // b if b else 0) ^ (1 if b and b < (1 << 128) and b % (1 << 64) == 0 and b >> 64 and a >= b else 0)),
 'SMOD of -2^255 by -1 gives -2^255': ('SMOD', lambda a, b, c: S if (a == S and b == M) else evm.ref_smod(a, b)),
 'BYTE index 31 returns the byte at index 30': ('BYTE', lambda a, b, c: evm.ref_byte(30, b) if a == 31 else evm.ref_byte(a, b)),
 'SHL by 255 clears the word': ('SHL', lambda a, b, c: 0 if a == 255 else ((b << a) & M if a < 256 else 0)),
 'XOR wrong only when both operands are all ones': ('XOR', lambda a, b, c: 1 if a == M and b == M else a ^ b),
}
def main(binary, out):
    V = battery.vectors() + targeted.vectors()
    lines = ''.join(f'{o} {a:#x} {b:#x} {c:#x}\n' for o, a, b, c in V)
    res = subprocess.run([binary], input=lines.encode(), capture_output=True, check=True).stdout.decode().split('\n')
    rep = {'binary': binary, 'faults': []}
    for name, (op, fn) in FAULTS.items():
        keep = evm.REF[op]; evm.REF[op] = fn
        n = sum(1 for (o, a, b, c), r in zip(V, res) if r != 'SKIP' and int(r, 16) != battery.reference(o, a, b, c, b''))
        evm.REF[op] = keep
        rep['faults'].append({'fault': name, 'vectorsDiffering': n, 'caught': n > 0}); print(name, n)
    rep['caught'] = sum(f['caught'] for f in rep['faults']); rep['planted'] = len(FAULTS)
    json.dump(rep, open(out, 'w'), indent=1); print(rep['caught'], 'of', rep['planted'])
if __name__ == '__main__': main(sys.argv[1], sys.argv[2])
