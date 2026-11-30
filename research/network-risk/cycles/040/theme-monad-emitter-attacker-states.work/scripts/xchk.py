"""Outside check of the cycle 27 x86 model (x86emu.py): Monad's open-source 256 bit helpers, compiled here from the
monad v0.16.7 source with the system gcc (build/xchk/xchk), run natively by this machine's processor and, from the objdump
text of the same linked machine code, in the model, on the same operands. A third column, Python integers, says which side
is wrong if they differ. usage: python3 -I xchk.py <ncases> <seed> [fault]"""
import sys, os, json, random, subprocess, time, hashlib
N, SEED = int(sys.argv[1]), int(sys.argv[2]); FAULT = sys.argv[3] if len(sys.argv) > 3 else None
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '/home/user/v4-core/research/network-risk/cycles/027/theme-monad-package-read.work/scripts')
import x86emu
from x86emu import CPU, Prog, Stop
BIN = os.path.join(W, 'build', 'xchk', 'xchk')
txt = subprocess.run(['objdump', '-d', '-M', 'intel', '--no-show-raw-insn', '--start-address=0x401f00', '--stop-address=0x403800', BIN], capture_output=True, text=True).stdout
open(os.path.join(W, 'out', 'xchk-objdump.txt'), 'w').write(txt)
if FAULT:
    # planted faults in the model's input text: one instruction of the routine changed
    FT = {'adc-as-add': ('adc ', 'add '), 'sbb-as-sub': ('sbb ', 'sub '), 'shld-count': ('shld', 'shld')}
    a, b = FT[FAULT]; i = txt.index(a, txt.index('<_ZN5monad9knuth_divEmPmmPKmS0_>:')); txt = txt[:i] + b + txt[i + len(a):]
p = Prog(txt)
ENT = {0: p.labels['x_mulmod'], 1: p.labels['x_addmod'], 2: p.labels['x_udiv'], 3: p.labels['x_umod']}
M = (1 << 256) - 1
REF = {0: lambda a, b, n: (a * b) % n if n else 0, 1: lambda a, b, n: (a + b) % n if n else 0, 2: lambda a, b, n: a // b if b else 0, 3: lambda a, b, n: a % b if b else 0}
rnd = random.Random(SEED)
def word():
    r = rnd.random()
    if r < 0.1: return rnd.choice([0, 1, 2, M, M - 1, 1 << 255, 1 << 128, (1 << 128) - 1, 1 << 96, (1 << 96) - 1, 1 << 160, (1 << 160) - 1, 1 << 64, (1 << 64) - 1, 10 ** 6, 997000])
    if r < 0.35: return rnd.getrandbits(rnd.choice([1, 8, 32, 63, 64, 65, 96, 127, 128, 129, 160, 192, 193, 255]))
    if r < 0.5: return (rnd.getrandbits(64) << (64 * rnd.randrange(4))) & M
    if r < 0.6: return ((1 << rnd.randrange(256)) + rnd.choice([-1, 0, 1])) & M
    return rnd.getrandbits(256)
cases = []
for i in range(N):
    op = i % 4; a, b, n = word(), word(), word()
    if i % 16 == 0: op = 0; a = rnd.getrandbits(128); b = rnd.getrandbits(160); n = rnd.choice([1 << 96, M, 10 ** 6, rnd.getrandbits(128) | 1])       # the PoolManager's MULMOD shapes
    if i % 16 == 4: op = 2; a = rnd.getrandbits(127) << 128; b = rnd.getrandbits(128) or 1                                                         # donate: (amount << 128) / liquidity
    if i % 16 == 8:
        # Knuth division corner: divisor top limb all ones or just above a power of two, dividend close to a multiple
        b = (rnd.choice([M >> 64 * rnd.randrange(3), (1 << 63) << 64 * rnd.randrange(1, 4)]) | rnd.getrandbits(64)) & M; a = (b * rnd.getrandbits(rnd.choice([1, 64, 128])) + rnd.choice([-1, 0, 1])) & M; op = rnd.choice([2, 3])
    cases.append((op, a, b, n))
inp = os.path.join(W, 'out', 'xchk-in-s%d.bin' % SEED); outp = os.path.join(W, 'out', 'xchk-native-s%d.bin' % SEED)
with open(inp, 'wb') as f:
    for op, a, b, n in cases: f.write(bytes([op]) + a.to_bytes(32, 'little') + b.to_bytes(32, 'little') + n.to_bytes(32, 'little'))
subprocess.run([BIN, inp, outp], check=True)
nat = open(outp, 'rb').read(); assert len(nat) == 32 * N
t0 = time.time(); bad = []; mn = set(); stats = {'cases': N, 'modelEqNative': 0, 'nativeEqPython': 0, 'modelEqPython': 0, 'byOp': {}, 'stops': 0}
class C2(CPU):
    def step(self, pc):
        mn.add(self.p.ins[pc].split()[0]); return super().step(pc)
for i, (op, a, b, n) in enumerate(cases):
    cpu = C2(p, externs={})
    R, A, B, NN = 0x100000, 0x100100, 0x100200, 0x100300
    cpu.write(A, 32, a); cpu.write(B, 32, b); cpu.write(NN, 32, n); cpu.write(R, 32, int.from_bytes(b'\xee' * 32, 'little'))
    for r in x86emu.REG64:
        if r not in ('rsp',): cpu.r[r] = rnd.getrandbits(64)
    try:
        cpu.call(ENT[op], [R, A, B, NN] if op < 2 else [R, A, B]); got = cpu.read(R, 32)
    except Stop as e:
        stats['stops'] += 1; got = None
        if len(bad) < 10: bad.append({'i': i, 'stop': str(e)[:200]})
    nv = int.from_bytes(nat[32 * i:32 * i + 32], 'little'); pv = REF[op](a, b, n)
    stats['modelEqNative'] += int(got == nv); stats['nativeEqPython'] += int(nv == pv); stats['modelEqPython'] += int(got == pv)
    k = ['mulmod', 'addmod', 'udiv', 'umod'][op]; stats['byOp'][k] = stats['byOp'].get(k, 0) + 1
    if got != nv and len(bad) < 10: bad.append({'i': i, 'op': k, 'a': hex(a), 'b': hex(b), 'n': hex(n), 'model': hex(got) if got is not None else None, 'native': hex(nv), 'python': hex(pv)})
out = {'seed': SEED, 'fault': FAULT, 'binary': BIN, 'binarySha256': hashlib.sha256(open(BIN, 'rb').read()).hexdigest(), 'stats': stats, 'mnemonicsRun': sorted(mn), 'examples': bad, 'seconds': round(time.time() - t0, 1),
       'cpu': [l.split(':')[1].strip() for l in open('/proc/cpuinfo') if l.startswith('model name')][:1]}
json.dump(out, open(os.path.join(W, 'out', 'xchk%s-s%d.json' % ('-' + FAULT if FAULT else '', SEED)), 'w'), indent=1)
print(json.dumps(out, indent=0)[:1800])
