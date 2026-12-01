"""Measure what the transition check can see. Faults are planted in this unit's interpreter; a fault counts as caught
when verify.py no longer closes the transition (a word, the storage root, a log, a return value or an outgoing call
differs from what the network committed).
  faults.py systematic     every fault model on every closed transition; reports exposed and caught per chain
  faults.py random <n>     n single faults: one execution of one opcode gets one flipped result bit
"""
import json, sys, os, random, glob
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import verify, sevm
M = 1 << 256; MASK = M - 1
_cache = {}; _orig = verify.check_side
def cached(cap, tag, cid):
    k = (cid, cap["start"], cap["end"], tag)
    if k not in _cache: _cache[k] = _orig(cap, tag, cid)
    return _cache[k]
verify.check_side = cached

def files():
    out = []
    for c in (137, 56, 43114):
        for l in open(os.path.join(HERE, "out", f"verify_{c}.jsonl")):
            d = json.loads(l)
            if d.get("ok"): out.append((c, d["file"]))
    return out

class Model:
    """A fault model: opcode, a predicate on the operands, and the wrong result. hits counts executions it changed."""
    def __init__(self, name, op, fn): self.name, self.op, self.fn, self.hits = name, op, fn, 0
    def __call__(self, res, m):
        new = self.fn(res, m.last)
        if new is not None and new % M != res: self.hits += 1; return new
        return res

def models():
    u = lambda x: x % M
    return [
     Model("MULMOD off by one when the product is wide and the modulus is 2^256-1", 0x09, lambda r, l: r + 1 if l[0] * l[1] >= M and l[2] == MASK else None),
     Model("MULMOD not reduced when the product is wide and the modulus is below 2^256-1", 0x09, lambda r, l: (l[0] * l[1]) % M if l[2] and l[0] * l[1] >= M and l[2] != MASK else None),
     Model("MULMOD returns the low half of the product for any wide product", 0x09, lambda r, l: (l[0] * l[1]) % M if l[2] and l[0] * l[1] >= M else None),
     Model("MULMOD off by one for narrow products with modulus 2^256-1", 0x09, lambda r, l: r ^ 1 if l[0] * l[1] < M and l[2] == MASK and l[0] * l[1] else None),
     Model("SAR fills with zeros for negative values", 0x1d, lambda r, l: (l[1] % M) >> l[0] if l[1] < 0 and l[0] < 256 else None),
     Model("SAR by 255 returns 0 for negative values", 0x1d, lambda r, l: 0 if l[1] < 0 and l[0] == 255 else None),
     Model("SDIV rounds toward minus infinity", 0x05, lambda r, l: u(l[0] // l[1]) if l[1] else None),
     Model("SMOD takes the sign of the divisor", 0x07, lambda r, l: u(l[0] % l[1]) if l[1] else None),
     Model("SIGNEXTEND from byte 2 does not extend", 0x0b, lambda r, l: l[1] & 0xffffff if l[0] == 2 else None),
     Model("SIGNEXTEND from byte 15 does not extend", 0x0b, lambda r, l: l[1] & ((1 << 128) - 1) if l[0] == 15 else None),
     Model("SIGNEXTEND from byte 1 does not extend", 0x0b, lambda r, l: l[1] & 0xffff if l[0] == 1 else None),
     Model("BYTE counts from the low end", 0x1a, lambda r, l: (l[1] >> (8 * l[0])) & 0xff if l[0] < 32 else None),
     Model("DIV off by one for dividends above 2^255", 0x04, lambda r, l: r + 1 if l[1] and l[0] >> 255 else None),
     Model("DIV off by one for divisors of four limbs", 0x04, lambda r, l: r + 1 if l[1] >> 192 else None),
     Model("SLT compares unsigned", 0x12, lambda r, l: int(l[0] % M < l[1] % M)),
     Model("SGT compares unsigned", 0x13, lambda r, l: int(l[0] % M > l[1] % M)),
     "jumpi_low64", "mcopy_forward",
    ]

def systematic():
    fl = files(); res = []; verify.STEP_LIMIT = 1_200_000
    logp = os.path.join(HERE, "out", "faults_systematic.log"); done = {}
    if os.path.exists(logp):
        for l in open(logp):
            try: d = json.loads(l); done[d["fault"]] = d
            except Exception: pass
    for mdl in models():
        nm = mdl if isinstance(mdl, str) else mdl.name
        if nm in done: res.append(done[nm]); continue
        row = {"fault": mdl if isinstance(mdl, str) else mdl.name, "byChain": {}}
        for c, f in fl:
            b = row["byChain"].setdefault(str(c), {"transitions": 0, "exposed": 0, "caught": 0, "missed": []})
            b["transitions"] += 1
            if isinstance(mdl, str):
                # flags: no exposure counter, the check is whether any transition notices
                orig = sevm.Machine.__init__
                def init(self, *a, _o=orig, **k): _o(self, *a, **k); self.flags = {mdl}
                sevm.Machine.__init__ = init
                try: r = verify.verify(os.path.join(HERE, f))
                finally: sevm.Machine.__init__ = orig
                if not r["ok"]: b["exposed"] += 1; b["caught"] += 1
            else:
                mdl.hits = 0
                r = verify.verify(os.path.join(HERE, f), fault=(mdl.op, mdl))
                if mdl.hits:
                    b["exposed"] += 1
                    if not r["ok"]: b["caught"] += 1
                    elif len(b["missed"]) < 5: b["missed"].append(f)
        res.append(row); print(json.dumps(row), flush=True)
    json.dump(res, open(os.path.join(HERE, "out", "faults_systematic.json"), "w"), indent=1)

OPS = {0x01: "ADD", 0x02: "MUL", 0x03: "SUB", 0x04: "DIV", 0x05: "SDIV", 0x06: "MOD", 0x07: "SMOD", 0x09: "MULMOD", 0x0b: "SIGNEXTEND", 0x10: "LT", 0x11: "GT",
       0x12: "SLT", 0x13: "SGT", 0x14: "EQ", 0x15: "ISZERO", 0x16: "AND", 0x17: "OR", 0x18: "XOR", 0x19: "NOT", 0x1a: "BYTE", 0x1b: "SHL", 0x1c: "SHR", 0x1d: "SAR",
       0x20: "KECCAK256", 0x35: "CALLDATALOAD", 0x51: "MLOAD", 0x54: "SLOAD", 0x5c: "TLOAD", 0x3d: "RETURNDATASIZE", 0x36: "CALLDATASIZE"}
def rand(n, seed=40, mode="anybit"):
    rnd = random.Random(seed); fl = files(); res = {}
    base = {}
    for _ in range(n):
        c, f = rnd.choice(fl); p = os.path.join(HERE, f)
        if p not in base: base[p] = verify.verify(p)
        ops = base[p]  # counts of executed opcodes come from a clean run
        op = rnd.choice(list(OPS))
        m0 = sevm.Machine(1, b"", None, None, 0)
        cnt = {"n": 0}
        # count executions of op in a clean run by a counting hook that changes nothing
        def count(res_, m): cnt["n"] += 1; return res_
        verify.verify(p, fault=(op, count))
        if cnt["n"] == 0: continue
        k = rnd.randrange(cnt["n"]); bit = rnd.randrange(256) if mode == "anybit" else 0; st = {"i": 0}
        def flip(res_, m):
            st["i"] += 1
            return res_ ^ (1 << bit) if st["i"] - 1 == k else res_
        r = verify.verify(p, fault=(op, flip))
        row = res.setdefault(OPS[op], {"planted": 0, "caught": 0, "missed": []})
        row["planted"] += 1
        if not r["ok"]: row["caught"] += 1
        elif len(row["missed"]) < 4: row["missed"].append({"file": f, "occurrence": k, "of": cnt["n"], "bit": bit})
    tot = {"planted": sum(r["planted"] for r in res.values()), "caught": sum(r["caught"] for r in res.values())}
    json.dump({"seed": seed, "mode": mode, "total": tot, "byOpcode": res}, open(os.path.join(HERE, "out", "faults_random.json" if mode == "anybit" else "faults_random_lsb.json"), "w"), indent=1)
    print(json.dumps(tot)); print(json.dumps({k: (v["planted"], v["caught"]) for k, v in sorted(res.items())}))

if __name__ == "__main__":
    if sys.argv[1] == "systematic": systematic()
    else: rand(int(sys.argv[2]), mode=sys.argv[3] if len(sys.argv) > 3 else "anybit")
