"""Measure the AArch64 comparison: plant one fault at a time in the model and see whether up to 5,000 cases notice.
Writes out/a64-faults.json."""
import sys, os, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..', '..'); sys.path.insert(0, HERE)
import a64_compare as A, cpu_compare as C, a64emu
M64 = (1 << 64) - 1
def f_umulh(cpu):
    def bad(o):
        v = (cpu.rr(o[1]) * cpu.rr(o[2])) >> 64; cpu.wr(o[0], M64 if v == M64 - 1 else v)
    cpu.i_umulh = bad
def f_adcs(cpu): cpu.i_adcs = lambda o: cpu._addsub(o, False, True, 0)
def f_sbcs(cpu): cpu.i_sbcs = lambda o: cpu._addsub(o, True, True, 1)
def f_udiv(cpu):
    def bad(o):
        d = cpu.rr(o[2]); q = 0 if d == 0 else cpu.rr(o[1]) // d; cpu.wr(o[0], q - 1 if q == 0xffffffff else q)
    cpu.i_udiv = bad
def f_lsr(cpu):
    orig = cpu.i_lsr
    def bad(o):
        if not o[2].startswith('#') and cpu.rr(o[2]) % cpu.width(o[0]) == 63: cpu.wr(o[0], 0); return
        orig(o)
    cpu.i_lsr = bad
def f_ror(cpu):
    orig = cpu.i_ror
    def bad(o):
        orig(o)
        if o[2].startswith('#') and a64emu.imm(o[2]) == 61: cpu.wr(o[0], cpu.rr(o[0]) ^ 1)
    cpu.i_ror = bad
def f_csel(cpu):
    def bad(o): cpu.wr(o[0], cpu.rr(o[1]) if (cpu.cc(o[3]) or (o[3] == 'lo' and cpu.z)) else cpu.rr(o[2]))
    cpu.i_csel = bad
PLAN = [('umulh one too high for the largest high half', f_umulh, ['mul256', 'mulmod256']), ('adcs ignores the carry in', f_adcs, ['add256', 'mul256', 'divrem512']), ('sbcs ignores the borrow', f_sbcs, ['sub256', 'divrem512']),
        ('udiv one too low for quotient 2^32-1', f_udiv, ['divrem512', 'mulmod256']), ('lsr by register count 63 gives zero', f_lsr, ['shr256', 'divrem512', 'sar256']),
        ('ror by 61 flips the low bit', f_ror, ['keccak_f']), ('csel treats lo as ls', f_csel, ['lt256', 'select256', 'divrem512', 'slt256'])]
nat = C.Native(os.path.join(C.BUILD, 'gcc-O2.so')); out = []
orig_cpu = a64emu.CPU
for name, fault, routines in PLAN:
    class Patched(orig_cpu):
        def __init__(self, *a, **k): super().__init__(*a, **k); fault(self)
    a64emu.CPU = Patched; rec = {'fault': name, 'caught': False, 'runs': []}
    for r in routines:
        rnd = random.Random(4343); n = 60 if r == 'keccak_f' else 5000; eq = 0; hit = False
        for i in range(n):
            spec, returns = C.case_for(r, rnd); want = nat.run(r, spec, returns)
            try: got = A.run_model(r, spec, returns, {})
            except a64emu.Stop: continue
            if got != want: hit = True; break
            eq += 1
        rec['runs'].append({'routine': r, 'equalBeforeFirstDifference': eq, 'caught': hit})
        if hit: rec['caught'] = True; break
    out.append(rec); print(name, 'caught' if rec['caught'] else 'NOT CAUGHT', rec['runs'][-1], flush=True)
a64emu.CPU = orig_cpu
summ = {'faults': len(out), 'caught': sum(r['caught'] for r in out), 'notCaught': [r['fault'] for r in out if not r['caught']], 'seed': 4343}
json.dump({'summary': summ, 'faults': out}, open(os.path.join(W, 'out', 'a64-faults.json'), 'w'), indent=1); print(json.dumps(summ))
