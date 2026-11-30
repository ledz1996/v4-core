"""The review's x86-64 CPU model against this machine's processor, on the same machine code and the same operands.

The model (cycles/038/theme-ethereum-client-binaries-lift.work/scripts/emu: x86emu.py, x86emu2.py, x86vec.py) interprets
objdump text. Here the text is the disassembly of a shared object compiled in this work directory from scripts/cpu/*.c.
The same shared object is loaded with ctypes and run by the processor. Every output word and every returned flag
word is compared. A case the model cannot execute (an instruction it does not model) is counted as a gap, never as a pass.

usage: cpu_compare.py <lib name without .so> <routine> <cases> <seed> <out.json> [--fault name]"""
import sys, os, json, struct, ctypes, random, subprocess, time, re, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..', '..'); BUILD = os.path.join(W, 'build', 'cpu')
EMU = os.path.join(W, '..', '..', '038', 'theme-ethereum-client-binaries-lift.work', 'scripts', 'emu')
sys.path.insert(0, EMU)
import x86emu, x86emu2, x86vec
from x86emu import Stop
M64 = (1 << 64) - 1


def elf_image(path):
    b = open(path, 'rb').read()
    assert b[:4] == b'\x7fELF' and b[4] == 2
    phoff, = struct.unpack_from('<Q', b, 0x20); phentsize, phnum = struct.unpack_from('<HH', b, 0x36)
    hi = 0; segs = []
    for i in range(phnum):
        p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from('<IIQQQQQQ', b, phoff + i * phentsize)
        if p_type == 1: segs.append((p_vaddr, p_offset, p_filesz, p_memsz)); hi = max(hi, p_vaddr + p_memsz)
    img = bytearray(hi)
    for va, off, fs, ms in segs: img[va:va + fs] = b[off:off + fs]
    return bytes(img), hi


def limbs(x, n): return [(x >> (64 * i)) & M64 for i in range(n)]
def unl(ls): return sum(v << (64 * i) for i, v in enumerate(ls))
EDGE64 = [0, 1, 2, 3, (1 << 63) - 1, 1 << 63, (1 << 63) + 1, M64 - 1, M64, 1 << 32, (1 << 32) - 1, 0x8000000000000001]
def r64(rnd): return rnd.choice(EDGE64) if rnd.random() < .35 else rnd.getrandbits(rnd.choice((1, 8, 32, 63, 64, 64)))
def rN(rnd, n, live=None):
    live = n if live is None else live
    return [r64(rnd) if i < live else 0 for i in range(n)]

A0 = 0x20000000  # operand area in model memory

# routine table: name -> (argument builder, description of ins/outs). Each case: list of ('in'|'out', nlimbs or bytes) buffers and scalar args.
def case_for(name, rnd):
    if name in ('mul256',): return [('buf', rN(rnd, 4, rnd.choice((1, 2, 3, 4, 4)))), ('buf', rN(rnd, 4, rnd.choice((1, 2, 3, 4, 4)))), ('out', 8)], False
    if name in ('add256', 'sub256'): return [('buf', rN(rnd, 4)), ('buf', rN(rnd, 4)), ('out', 4)], True
    if name in ('lt256', 'slt256'):
        a = rN(rnd, 4); b = list(a) if rnd.random() < .3 else rN(rnd, 4)
        if rnd.random() < .3: b[rnd.randrange(4)] = r64(rnd)
        return [('buf', a), ('buf', b)], True
    if name == 'iszero256': return [('buf', rN(rnd, 4, rnd.choice((0, 0, 1, 4))))], True
    if name == 'select256': return [('val', rnd.choice((0, 1, 2, M64, r64(rnd)))), ('buf', rN(rnd, 4)), ('buf', rN(rnd, 4)), ('out', 4)], False
    if name in ('shl256', 'shr256', 'sar256'):
        n = rnd.choice((0, 1, 2, 31, 32, 33, 62, 63, 64, 65, 66, 126, 127, 128, 129, 190, 191, 192, 193, 254, 255, 256, 257, 300, 1 << 32, M64, rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)))
        return [('buf', rN(rnd, 4)), ('val', n), ('out', 4)], False
    if name == 'divrem512':
        vn = rnd.choice((0, 1, 1, 2, 2, 3, 3, 4, 4, 4)); un = rnd.choice((0, 1, 2, 3, 4, 5, 6, 7, 8, 8, 8))
        d = rN(rnd, 4, vn); n = rN(rnd, 8, un)
        if vn >= 2 and rnd.random() < .4:  # shapes that force the quotient digit estimate to be corrected: top limbs of dividend equal the divisor's
            n = list(n); k = rnd.randrange(vn - 1, 8); n[k] = d[vn - 1]
            if k >= 1 and rnd.random() < .5: n[k - 1] = d[vn - 2]
            if rnd.random() < .5: d = list(d); d[vn - 1] |= 1 << 63
        return [('buf', n), ('buf', d), ('out', 8), ('out', 4)], True
    if name in ('mulmod256', 'addmod256'):
        m = rN(rnd, 4, rnd.choice((0, 1, 2, 3, 4, 4, 4)))
        if rnd.random() < .15: m = [M64] * 4
        a = rN(rnd, 4); b = rN(rnd, 4)
        if rnd.random() < .1: a = [M64] * 4
        if rnd.random() < .1: b = [M64] * 4
        return [('buf', a), ('buf', b), ('buf', m), ('out', 4)], False
    if name == 'keccak_f': return [('inout', rN(rnd, 25, rnd.choice((0, 1, 25, 25))))], False
    if name in ('jumpdest_scalar', 'jumpdest_vector'):
        n = rnd.choice((0, 1, 7, 8, 15, 16, 17, 31, 32, 33, 47, 48, 63, 64, 65, rnd.randrange(0, 160)))
        mode = rnd.random()
        if mode < .25: code = bytes(rnd.choice((0x5b, 0x00, 0x01, 0x5f, 0x5a, 0x80)) for _ in range(n))  # blocks without PUSH: the vector path
        elif mode < .5: code = bytes(rnd.choice((0x5b, 0x5b, 0x60, 0x61, 0x7f, 0x7e, 0x00, 0x5f, 0x80, 0xff)) for _ in range(n))
        else: code = bytes(rnd.getrandbits(8) for _ in range(n))
        return [('bytes', code), ('val', n), ('outbytes', (n + 7) // 8)], True
    raise KeyError(name)


def python_ref(name, bufs, vals):
    """Plain Python integers, used only as a third opinion in the report. The verdict is native against model."""
    return None


class Native:
    def __init__(self, path): self.lib = ctypes.CDLL(path)
    def run(self, name, spec, returns):
        f = getattr(self.lib, name); f.restype = ctypes.c_uint64; args = []; outs = []
        for kind, v in spec:
            if kind == 'buf': a = (ctypes.c_uint64 * len(v))(*v); args.append(a)
            elif kind == 'inout': a = (ctypes.c_uint64 * len(v))(*v); args.append(a); outs.append(('l', a))
            elif kind == 'out': a = (ctypes.c_uint64 * v)(*([0xdeadbeefdeadbeef] * v)); args.append(a); outs.append(('l', a))
            elif kind == 'val': args.append(ctypes.c_uint64(v))
            elif kind == 'bytes': a = (ctypes.c_uint8 * max(1, len(v)))(*v); args.append(a)
            elif kind == 'outbytes': a = (ctypes.c_uint8 * max(1, v))(*([0xa5] * max(1, v))); args.append(a); outs.append(('b', a, v))
        r = f(*args)
        res = [list(o[1]) if o[0] == 'l' else list(o[1])[:o[2]] for o in outs]
        return (r if returns else None), res


class Model:
    def __init__(self, name, fault=None):
        text = open(os.path.join(BUILD, name + '.dis')).read()
        self.prog = x86emu.Prog(x86emu2.rewrite_rip(text)); self.img, self.hi = elf_image(os.path.join(BUILD, name + '.so'))
        self.fault = fault; self.counts = {}
    def run(self, name, spec, returns):
        cpu = x86vec.VCPU(self.prog, self.img, self.hi)
        if self.fault: self.fault(cpu)
        args = []; outs = []; p = A0
        for kind, v in spec:
            if kind in ('buf', 'inout'):
                for i, x in enumerate(v): cpu.write(p + 8 * i, 8, x)
                args.append(p)
                if kind == 'inout': outs.append(('l', p, len(v)))
                p += 8 * len(v) + 64
            elif kind == 'out':
                for i in range(v): cpu.write(p + 8 * i, 8, 0xdeadbeefdeadbeef)
                args.append(p); outs.append(('l', p, v)); p += 8 * v + 64
            elif kind == 'val': args.append(v)
            elif kind == 'bytes':
                for i, x in enumerate(v): cpu.write(p + i, 1, x)
                args.append(p); p += len(v) + 64 + (-len(v)) % 8
            elif kind == 'outbytes':
                for i in range(max(1, v)): cpu.write(p + i, 1, 0xa5)
                args.append(p); outs.append(('b', p, v)); p += v + 64 + (-v) % 8
        r = cpu.call(self.prog.labels[name], args)
        for k, n in cpu.count.items(): self.counts[k] = self.counts.get(k, 0) + n
        res = [[cpu.read(o[1] + 8 * i, 8) for i in range(o[2])] if o[0] == 'l' else [cpu.read(o[1] + i, 1) for i in range(o[2])] for o in outs]
        return (r if returns else None), res


FAULTS = {}
def fault(name):
    def deco(f): FAULTS[name] = f; return f
    return deco

@fault('adc-drops-carry-in')
def _f1(cpu):
    cpu.i_adc = lambda o, pc, n: cpu._add(cpu.opnd(o[0]), cpu.opnd(o[1]), 0)
@fault('mul-high-half-off-by-one')
def _f2(cpu):
    orig_mul = cpu.i_mul
    def bad(o, pc, n):
        orig_mul(o, pc, n)
        if cpu.r['rdx'] == M64 - 1: cpu.r['rdx'] = M64  # wrong only for the largest high half
    cpu.i_mul = bad
    if hasattr(cpu, 'i_mulx'):
        orig_mulx = cpu.i_mulx
        def badx(o, pc, n):
            orig_mulx(o, pc, n)
            v, b = cpu.getr(o[0].strip())
            if v == M64 - 1: cpu.setr(o[0].strip(), M64)
        cpu.i_mulx = badx
@fault('div-remainder-off-when-quotient-max')
def _f3(cpu):
    orig = cpu.i_div
    def bad(o, pc, n):
        orig(o, pc, n)
        if cpu.r['rax'] == M64: cpu.r['rdx'] ^= 1
    cpu.i_div = bad
@fault('shr-count-64-treated-as-0-on-shrd')
def _f4(cpu):
    orig = cpu.i_shrd
    def bad(o, pc, n):
        d = cpu.opnd(o[0]); before = cpu.get(d); orig(o, pc, n)
        c = cpu.get(cpu.opnd(o[2])) & 63
        if c == 63: cpu.put(d, before)
    cpu.i_shrd = bad
@fault('sbb-borrow-flag-inverted-on-equal')
def _f5(cpu):
    orig = cpu._sub
    def bad(d, s, borrow, store=True):
        orig(d, s, borrow, store)
        if borrow and cpu.zf: cpu.cf ^= 1
    cpu._sub = bad
@fault('cmov-condition-b-as-be')
def _f6(cpu):
    orig = cpu.cond
    cpu.cond = lambda cc: orig('be') if cc == 'b' else orig(cc)
@fault('pcmpeqb-misses-lane-15')
def _f7(cpu):
    for nm in ('i_pcmpeqb', 'i_vpcmpeqb'):
        if hasattr(cpu, nm):
            orig = getattr(cpu, nm)
            def bad(o, pc, n, _orig=orig):
                _orig(o, pc, n)
                dst = o[0].strip(); v, b = cpu.getr(dst); cpu.setr(dst, v & ~(0xff << 120))
            setattr(cpu, nm, bad)
@fault('rol-by-one-less')
def _f8(cpu):
    if hasattr(cpu, 'i_rol'):
        orig = cpu.i_rol
        def bad(o, pc, n):
            orig(o, pc, n)
            d = cpu.opnd(o[0]); v = cpu.get(d); b = d[2]
            if len(o) > 1 and cpu.get(cpu.opnd(o[1])) % b == 62: cpu.put(d, ((v >> 1) | (v << (b - 1))) & ((1 << b) - 1))
        cpu.i_rol = bad


def main():
    lib, routine, n, seed, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    fname = sys.argv[7] if len(sys.argv) > 7 and sys.argv[6] == '--fault' else None
    nat = Native(os.path.join(BUILD, lib + '.so')); mod = Model(lib, FAULTS[fname] if fname else None)
    rnd = random.Random(seed); bad = []; gaps = {}; ok = 0; t0 = time.time(); steps = 0
    for i in range(n):
        spec, returns = case_for(routine, rnd)
        want = nat.run(routine, spec, returns)
        try: got = mod.run(routine, spec, returns)
        except Stop as e:
            k = re.sub(r' at [0-9a-f]+.*', '', str(e))[:80]; gaps[k] = gaps.get(k, 0) + 1; continue
        if got == want: ok += 1
        else:
            if len(bad) < 50: bad.append({'case': i, 'inputs': [[hex(x) for x in v] if isinstance(v, list) else (v.hex() if isinstance(v, bytes) else v) for k, v in spec], 'processor': str(want), 'model': str(got)})
            else: bad.append(None)
        if fname and bad: break
    res = {'lib': lib, 'libSha256': hashlib.sha256(open(os.path.join(BUILD, lib + '.so'), 'rb').read()).hexdigest(), 'routine': routine, 'cases': n, 'seed': seed, 'fault': fname,
           'equal': ok, 'different': len(bad), 'modelGaps': gaps, 'instructionsExecutedInModel': sum(mod.counts.values()), 'mnemonics': dict(sorted(mod.counts.items(), key=lambda kv: -kv[1])),
           'seconds': round(time.time() - t0, 1), 'mismatches': [b for b in bad if b][:50]}
    json.dump(res, open(out, 'w'), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ('mnemonics', 'mismatches', 'libSha256')}))
    if bad and not fname: print(json.dumps(bad[0])[:600])


if __name__ == '__main__': main()
