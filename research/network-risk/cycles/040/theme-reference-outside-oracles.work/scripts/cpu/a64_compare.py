"""The review's AArch64 model (cycles/038 .../emu/a64emu.py) on routines.c compiled for AArch64 by clang, against this
machine's processor running the same C source compiled for x86-64 by gcc. No AArch64 processor is available here, so this
is a weaker check than cpu_compare.py: an equal result needs the model, clang's AArch64 code and gcc's x86-64 code to
agree, and a difference could come from any of the three.
usage: a64_compare.py <routine> <cases> <seed> <out.json>"""
import sys, os, json, struct, random, time, re
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..', '..'); sys.path.insert(0, HERE)
import cpu_compare as C
import a64emu
SO = os.path.join(W, 'build', 'a64', 'routines-a64.so'); DIS = os.path.join(W, 'build', 'a64', 'routines-a64.dis')
img, hi = C.elf_image(SO)
text = open(DIS).read(); prog = a64emu.Prog([text])
labels = {m.group(2): int(m.group(1), 16) for m in re.finditer(r'^([0-9a-f]+) <([^>]+)>:', text, re.M)}
def run_model(name, spec, returns, counts):
    mem = a64emu.Mem(img, 0, hi); mem.add(0x20000000, 1 << 16); stack = mem.add(0x70000000, 1 << 16)
    cpu = a64emu.CPU(prog, mem); cpu.x[31] = 0x70000000 + (1 << 16) - 256
    args = []; outs = []; p = 0x20000000
    for kind, v in spec:
        if kind in ('buf', 'inout'):
            for i, x in enumerate(v): mem.write(p + 8 * i, 8, x)
            args.append(p)
            if kind == 'inout': outs.append(('l', p, len(v)))
            p += 8 * len(v) + 64
        elif kind == 'out':
            for i in range(v): mem.write(p + 8 * i, 8, 0xdeadbeefdeadbeef)
            args.append(p); outs.append(('l', p, v)); p += 8 * v + 64
        elif kind == 'val': args.append(v)
        elif kind == 'bytes':
            for i, x in enumerate(v): mem.write(p + i, 1, x)
            args.append(p); p += len(v) + 64 + (-len(v)) % 8
        elif kind == 'outbytes':
            for i in range(max(1, v)): mem.write(p + i, 1, 0xa5)
            args.append(p); outs.append(('b', p, v)); p += v + 64 + (-v) % 8
    r = cpu.call(labels[name], args)
    counts['steps'] = counts.get('steps', 0) + cpu.steps
    for a in cpu.visited:
        mn = prog.ins[a][0]; counts.setdefault('mn', set()).add(mn)
    res = [[mem.read(o[1] + 8 * i, 8) for i in range(o[2])] if o[0] == 'l' else [mem.read(o[1] + i, 1) for i in range(o[2])] for o in outs]
    return (r if returns else None), res
def main():
    routine, n, seed, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    nat = C.Native(os.path.join(C.BUILD, 'gcc-O2.so')); rnd = random.Random(seed); ok = 0; bad = []; gaps = {}; counts = {}; t0 = time.time()
    for i in range(n):
        spec, returns = C.case_for(routine, rnd); want = nat.run(routine, spec, returns)
        try: got = run_model(routine, spec, returns, counts)
        except a64emu.Stop as e:
            k = re.sub(r' at [0-9a-f]+.*', '', str(e))[:80]; gaps[k] = gaps.get(k, 0) + 1; continue
        if got == want: ok += 1
        elif len(bad) < 20: bad.append({'case': i, 'processorX86': str(want)[:300], 'modelA64': str(got)[:300]})
        else: bad.append(None)
    res = {'routine': routine, 'cases': n, 'seed': seed, 'equal': ok, 'different': len(bad), 'modelGaps': gaps, 'instructionsExecutedInModel': counts.get('steps', 0),
           'mnemonics': sorted(counts.get('mn', [])), 'seconds': round(time.time() - t0, 1), 'mismatches': [b for b in bad if b]}
    json.dump(res, open(out, 'w'), indent=1); print(json.dumps({k: v for k, v in res.items() if k not in ('mnemonics', 'mismatches')}))
    if bad: print(bad[0])
if __name__ == '__main__': main()
