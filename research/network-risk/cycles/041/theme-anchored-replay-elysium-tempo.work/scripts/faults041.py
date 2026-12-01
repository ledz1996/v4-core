"""Cycle 41 fault harness on this unit's closed transitions (Tempo and Elysium). A fault is planted in sevm.py, the
interpreter verify.py uses; it is caught when verify.py no longer closes the transition. For each value fault the
transitions are split into exposed (the fault changed at least one result) and caught.
  faults041.py <out.json> <file> ...     (Elysium files must carry header2; see ely_check.py)"""
import json, os, sys, copy
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import verify, sevm
M = 1 << 256; MASK = M - 1
class Model:
    def __init__(self, name, op, fn): self.name, self.op, self.fn, self.hits = name, op, fn, 0
    def __call__(self, res, m):
        new = self.fn(res, m.last)
        if new is not None and new % M != res: self.hits += 1; return new
        return res
def sx(k, x):
    if k >= 31: return x
    bit = 8 * k + 7; low = x & ((1 << (bit + 1)) - 1)
    return low | (MASK ^ ((1 << (bit + 1)) - 1)) if (x >> bit) & 1 else low
VALUE = [
 Model("MULMOD wrong limb 1 (bit 64 flipped) when the product is wide", 0x09, lambda r, l: r ^ (1 << 64) if l[2] and l[0] * l[1] >= M else None),
 Model("MULMOD wrong limb 2 (bit 128 flipped) when the product is wide", 0x09, lambda r, l: r ^ (1 << 128) if l[2] and l[0] * l[1] >= M else None),
 Model("MULMOD wrong limb 3 (bit 192 flipped) when the product is wide", 0x09, lambda r, l: r ^ (1 << 192) if l[2] and l[0] * l[1] >= M else None),
 Model("MULMOD limb 0 off by one for any product", 0x09, lambda r, l: (r + 1) % l[2] if l[2] else None),
 Model("MULMOD borrow lost between limb 0 and 1 (result minus 2^64 when limb 0 of the result is below limb 0 of a)", 0x09,
       lambda r, l: (r - (1 << 64)) % M if l[2] and (r & ((1 << 64) - 1)) < (l[0] & ((1 << 64) - 1)) and r >> 64 else None),
 Model("SIGNEXTEND extends from byte k+1", 0x0b, lambda r, l: sx(l[0] + 1, l[1]) if l[0] < 30 else None),
 Model("SIGNEXTEND extends from byte k-1", 0x0b, lambda r, l: sx(l[0] - 1, l[1]) if 0 < l[0] < 31 else None),
 Model("SLT compares unsigned (the verifier's signed LT)", 0x12, lambda r, l: int(l[0] % M < l[1] % M)),
 Model("SGT compares unsigned", 0x13, lambda r, l: int(l[0] % M > l[1] % M)),
]
def run(path, **kw): return verify.verify(path, **kw)
def main():
    outp = sys.argv[1]; files = sys.argv[2:]; verify.STEP_LIMIT = 2_000_000; res = {"files": files, "value": [], "structural": []}
    base = {f: run(f) for f in files}
    bad = [f for f in files if not base[f]["ok"]]
    if bad: raise SystemExit(f"clean run does not close: {bad}")
    for mdl in VALUE:
        row = {"fault": mdl.name, "transitions": len(files), "exposed": 0, "caught": 0, "missed": []}
        for f in files:
            mdl.hits = 0; r = run(f, fault=(mdl.op, mdl))
            if mdl.hits:
                row["exposed"] += 1
                if not r["ok"]: row["caught"] += 1
                else: row["missed"].append(os.path.basename(f))
        res["value"].append(row); print(json.dumps(row), flush=True)
    # transient word not rolled back on revert
    orig = sevm.Machine.restore
    def keep_t(self, s): self.written, self.balance = s[0], s[3]; del self.logs[s[2]:]
    sevm.Machine.restore = keep_t
    c = [os.path.basename(f) for f in files if not run(f)["ok"]]
    sevm.Machine.restore = orig
    res["structural"].append({"fault": "transient storage not rolled back when a frame reverts", "transitions": len(files), "caught": len(c), "which": c}); print(res["structural"][-1], flush=True)
    # transient wipe at the transaction boundary removed
    verify.KEEP_TRANSIENT = True
    c = [os.path.basename(f) for f in files if not run(f)["ok"]]
    verify.KEEP_TRANSIENT = False
    res["structural"].append({"fault": "transient storage not cleared at the transaction boundary", "transitions": len(files), "caught": len(c), "which": c}); print(res["structural"][-1], flush=True)
    # one storage write dropped: the first, the middle and the last SSTORE of each transition
    orig_init = sevm.Machine.__init__
    tot = caught = same = 0; missed = []
    for f in files:
        n = None
        def cnt_init(self, *a, _o=orig_init, **k): _o(self, *a, **k); self.drop_sstore = ()
        sevm.Machine.__init__ = cnt_init
        probe = {}
        def grab_init(self, *a, _o=orig_init, **k): _o(self, *a, **k); self.drop_sstore = (); probe["m"] = self
        sevm.Machine.__init__ = grab_init; run(f); n = getattr(probe["m"], "nsstore", 0)
        for idx in sorted({0, n // 2, n - 1}) if n else []:
            def drop_init(self, *a, _o=orig_init, _i=idx, **k): _o(self, *a, **k); self.drop_sstore = {_i}
            sevm.Machine.__init__ = drop_init
            r = run(f); tot += 1
            if not r["ok"]: caught += 1
            else:
                seq = probe["m"].sstore_seq; k, v = seq[idx]
                later = any(k2 == k for k2, _ in seq[idx + 1:])
                prev = next((v2 for k2, v2 in reversed(seq[:idx]) if k2 == k), None)
                missed.append({"file": os.path.basename(f), "index": idx, "of": n, "slotWrittenAgainLater": later, "valueAlreadyThere": prev == v})
        sevm.Machine.__init__ = orig_init
    res["structural"].append({"fault": "one SSTORE dropped (first, middle and last of each transition)", "planted": tot, "caught": caught, "missed": missed}); print(res["structural"][-1], flush=True)
    json.dump(res, open(outp, "w"), indent=1)
main()
