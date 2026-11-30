"""Second outside check of the x86 model, with the CPU class the chain runs use (cycle 32 helpers.CallCPU over the cycle 27
x86emu.py and the cycle 29 emdrv.py vector arms): the instruction forms of the emitted streams that the Monad helper check
does not execute, assembled here (build/xchk2/forms.S) and run natively and in the model on the same machine code.
usage: python3 -I xchk2.py <ncases> <seed> [fault]"""
import sys, os, json, random, subprocess, time, hashlib
N, SEED = int(sys.argv[1]), int(sys.argv[2]); FAULT = sys.argv[3] if len(sys.argv) > 3 else None
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mload40 as ML
W = ML.W; x86emu = ML.x86emu; helpers = ML.helpers; Stop = ML.Stop
BIN = os.path.join(W, 'build', 'xchk2', 'xchk2')
sym = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(['nm', BIN], capture_output=True, text=True).stdout.splitlines() if len(l.split()) == 3 and l.split()[2] in ('fA', 'fB', 'fC', 'fD', 'fE', 'fF')}
lo = min(sym.values()); hi = max(sym.values()) + 0x80
txt = subprocess.run(['objdump', '-d', '-M', 'intel', '--no-show-raw-insn', '--start-address=%#x' % lo, '--stop-address=%#x' % hi, BIN], capture_output=True, text=True).stdout
open(os.path.join(W, 'out', 'xchk2-objdump.txt'), 'w').write(txt)
if FAULT:
    a, b = {'setne-as-sete': ('setne ', 'sete  '), 'vpand-as-vpxor': ('vpand ', 'vpxor '), 'jnz-as-jz': ('jne ', 'je  ')}[FAULT]
    assert a in txt; txt = txt.replace(a, b)
p = x86emu.Prog(txt)
rnd = random.Random(SEED); M = (1 << 256) - 1
def word():
    r = rnd.random()
    if r < 0.15: return rnd.choice([0, 1, M, 1 << 255, (1 << 128) - 1, 1 << 128, 1 << 64, (1 << 64) - 1, 1 << 96])
    if r < 0.4: return rnd.getrandbits(rnd.choice([1, 32, 64, 65, 128, 160, 192]))
    if r < 0.5: return (rnd.getrandbits(64) << (64 * rnd.randrange(4))) & M
    return rnd.getrandbits(256)
cases = []
for i in range(N):
    fn = i % 6; a, b, c = word(), word(), word()
    if fn in (0, 2) and i % 4 == 0: b = a if i % 8 else (a + rnd.choice([-1, 1])) & M        # equal and one apart
    if fn == 1 and i % 3 == 0: a = 0
    cases.append((fn, a, b, c))
inp = os.path.join(W, 'out', 'xchk2-in-s%d.bin' % SEED); outp = os.path.join(W, 'out', 'xchk2-native-s%d.bin' % SEED)
with open(inp, 'wb') as f:
    for fn, a, b, c in cases: f.write(bytes([fn]) + a.to_bytes(32, 'little') + b.to_bytes(32, 'little') + c.to_bytes(32, 'little'))
subprocess.run([BIN, inp, outp], check=True); nat = open(outp, 'rb').read(); assert len(nat) == 96 * N
ENT = [sym[k] for k in ('fA', 'fB', 'fC', 'fD', 'fE', 'fF')]; mn = set()
class C2(helpers.CallCPU):
    def step(self, pc):
        mn.add(self.p.ins[pc].split()[0]); return super().step(pc)
stats = {'cases': N, 'modelEqNative': 0, 'stops': 0, 'byFn': {}}; bad = []; t0 = time.time()
A, B, C_, OUT = 0x200000, 0x200100, 0x200200, 0x200300
for i, (fn, a, b, c) in enumerate(cases):
    cpu = C2(p, {})
    for r in x86emu.REG64:
        if r != 'rsp': cpu.r[r] = rnd.getrandbits(64)
    for k in range(16): cpu.y[k] = rnd.getrandbits(256)
    cpu.write(A, 32, a); cpu.write(B, 32, b); cpu.write(C_, 32, c)
    for k in range(96): cpu.write(OUT + k, 1, 0)
    try:
        if fn == 0: cpu.call(ENT[0], [OUT, A, B, C_])
        elif fn == 1: cpu.call(ENT[1], [OUT, A, C_])
        elif fn in (2, 3, 5): cpu.call(ENT[fn], [OUT, A, B])
        else:
            cpu.call(ENT[4], [OUT, A, b & 7]); cpu.write(OUT, 8, (cpu.read(OUT, 8) - A) & ((1 << 64) - 1))
        got = bytes(cpu.read(OUT + k, 1) for k in range(96))
    except Stop as e:
        stats['stops'] += 1; got = None
        if len(bad) < 8: bad.append({'i': i, 'fn': fn, 'stop': str(e)[:160]})
    want = nat[96 * i:96 * i + 96]
    k = 'fABCDEF'[fn + 1]; d = stats['byFn'].setdefault('f' + k, [0, 0]); d[0] += 1; d[1] += int(got == want)
    stats['modelEqNative'] += int(got == want)
    if got is not None and got != want and len(bad) < 8: bad.append({'i': i, 'fn': fn, 'a': hex(a), 'b': hex(b), 'c': hex(c), 'model': got.hex(), 'native': want.hex()})
out = {'seed': SEED, 'fault': FAULT, 'binarySha256': hashlib.sha256(open(BIN, 'rb').read()).hexdigest(), 'stats': stats, 'mnemonicsRun': sorted(mn), 'examples': bad, 'seconds': round(time.time() - t0, 1)}
json.dump(out, open(os.path.join(W, 'out', 'xchk2%s-s%d.json' % ('-' + FAULT if FAULT else '', SEED)), 'w'), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != 'mnemonicsRun'}, indent=0)[:1500]); print(sorted(mn))
