#!/usr/bin/env python3
"""ProtocolFeeLibrary.calculateSwapFee (src/libraries/ProtocolFeeLibrary.sol:39-46): exhaustive over the whole
finite domain p in [0,4095] (every value the 0xfff mask lets through; valid is p<=1000), l in [0,1e6].
Model of the assembly block (EVM 256-bit ops; all intermediates < 2^37, so int64 is exact, and the SUB never
borrows - checked). Spec from the NatSpec at lines 36-37: fee = p + ceil(l*(1e6-p)/1e6), characterised as
c*1e6 >= p*1e6 + l*(1e6-p) > (c-1)*1e6. Also c <= 1e6, c >= p.
Negative controls: mask 0xff, ceil division, divisor 1e5."""
import numpy as np, sys, json, time
E = 1_000_000
l = np.arange(0, E + 1, dtype=np.int64)
def code(p, mask=0xfff, ceil=False, div=E):
    s = p & mask
    num = s * l
    d = (num + div - 1) // div if ceil else num // div
    return s + l - d, d
def run(variant, **kw):
    bad = {"spec": 0, "le1e6": 0, "gep": 0, "borrow": 0}
    first = None
    t = time.time()
    for p in range(4096):
        c, d = code(p, **kw)
        X = p * E + l * (E - p)
        f_spec = ~((c * E >= X) & ((c - 1) * E < X))
        f_le = c > E
        f_ge = c < p
        f_b = d > l
        for k, f in (("spec", f_spec), ("le1e6", f_le), ("gep", f_ge), ("borrow", f_b)):
            n = int(f.sum())
            if n:
                bad[k] += n
                if first is None and p <= 1000 and k != "borrow":
                    i = int(np.argmax(f)); first = dict(p=p, l=int(l[i]), got=int(c[i]), prop=k)
    dt = time.time() - t
    return dict(variant=variant, cases=4096 * (E + 1), bad=bad, first_valid_domain_failure=first, seconds=round(dt, 1))
out = []
out.append(run("code"))
out.append(run("NEG mask 0xff", mask=0xff))
out.append(run("NEG ceil", ceil=True))
out.append(run("NEG div 1e5", div=100000))
for o in out: print(o, flush=True)
ok = sum(out[0]["bad"].values()) == 0 and all(sum(o["bad"].values()) > 0 for o in out[1:])
print("ALL OK" if ok else "MISMATCH")
json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "swapfee_exhaustive.json", "w"), indent=1)
