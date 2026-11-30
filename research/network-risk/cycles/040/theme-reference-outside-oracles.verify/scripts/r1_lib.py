"""R1, route a: every battery and targeted vector whose opcode is pure arithmetic,
recomputed from its operands by an outside 256 bit library (a binary given as
argv[1] that reads 'OP a b c' lines) and compared with the expected word the
battery computes with evm.py. Prints counts per opcode. No RPC."""
import sys, os, json, subprocess, hashlib
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', 'tools', 'opdiff')
sys.path.insert(0, T)
import battery, targeted

def main(binary, out):
    V = [('battery', v) for v in battery.vectors()] + [('targeted', v) for v in targeted.vectors()]
    lines = ''.join(f'{o} {a:#x} {b:#x} {c:#x}\n' for _, (o, a, b, c) in V)
    res = subprocess.run([binary], input=lines.encode(), capture_output=True, check=True).stdout.decode().split('\n')
    per = {}; bad = []; skipped = {}
    mask_mod = 0
    for (src, (o, a, b, c)), r in zip(V, res):
        if r == 'SKIP':
            skipped[o] = skipped.get(o, 0) + 1; continue
        want = battery.reference(o, a, b, c, b'')
        got = int(r, 16)
        per[o] = per.get(o, 0) + 1
        if o == 'MULMOD' and c == (1 << 256) - 1: mask_mod += 1
        if got != want: bad.append({'set': src, 'op': o, 'a': hex(a), 'b': hex(b), 'c': hex(c), 'got': hex(got), 'want': hex(want)})
    rep = {'binary': binary, 'binarySha256': hashlib.sha256(open(binary, 'rb').read()).hexdigest(), 'vectors': len(V), 'compared': sum(per.values()), 'perOp': per, 'skippedNotArithmetic': skipped,
           'mulmodWithModulusAllOnes': mask_mod, 'mismatchCount': len(bad), 'mismatches': bad[:50]}
    json.dump(rep, open(out, 'w'), indent=1)
    print(json.dumps({k: rep[k] for k in ('vectors', 'compared', 'skippedNotArithmetic', 'mulmodWithModulusAllOnes', 'mismatchCount')}))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
