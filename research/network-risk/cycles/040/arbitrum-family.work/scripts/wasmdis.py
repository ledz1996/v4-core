"""Decode WebAssembly function bodies (MVP, sign extension, saturating truncation, bulk memory) and compare the Go
functions of one package between two GOARCH=wasm modules by name. Nothing is executed.

Normalisation, so that two links of the same compiled package compare equal:
  call N                -> the callee's Go name (from the function table of each module) or its import name
  i64.const that is a Go PC (PC_F = 0x1000 + code index, shifted left 16) -> (name of that function, PC_B)
  i32/i64 const that lies inside the module's data range in both modules -> ADDR (static data moves between links)
  call_indirect type index -> the function type it names
Usage: wasmdis.py compare <a.wasm> <b.wasm> <name prefix> <out.json>
       wasmdis.py dump <a.wasm> <exact function name>"""
import sys, os, json, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wasm_read import uleb, sections
from gopcln import load_memory, pclntab, sleb

NOIMM = set(range(0x45, 0xc5)) | {0x00, 0x01, 0x05, 0x0b, 0x0f, 0x1a, 0x1b}
def decode(b, i, end, starts=None):
    """Yield (opcode, immediates tuple) for the instruction stream b[i:end]. starts, when given, receives each opcode offset."""
    out = []
    while i < end:
        if starts is not None: starts.append(i)
        op = b[i]; i += 1
        if op in NOIMM: out.append((op, ()))
        elif op in (0x02, 0x03, 0x04):
            if b[i] == 0x40 or b[i] in (0x7f, 0x7e, 0x7d, 0x7c): out.append((op, (b[i],))); i += 1
            else: v, i = sleb(b, i); out.append((op, ("type", v)))
        elif op in (0x0c, 0x0d, 0x10, 0x20, 0x21, 0x22, 0x23, 0x24): v, i = uleb(b, i); out.append((op, (v,)))
        elif op == 0x0e:
            n, i = uleb(b, i); L = []
            for _ in range(n + 1): v, i = uleb(b, i); L.append(v)
            out.append((op, tuple(L)))
        elif op == 0x11: t, i = uleb(b, i); tb, i = uleb(b, i); out.append((op, (t, tb)))
        elif 0x28 <= op <= 0x3e: a, i = uleb(b, i); o, i = uleb(b, i); out.append((op, (a, o)))
        elif op in (0x3f, 0x40): out.append((op, (b[i],))); i += 1
        elif op in (0x41, 0x42): v, i = sleb(b, i); out.append((op, (v,)))
        elif op == 0x43: out.append((op, (bytes(b[i:i + 4]),))); i += 4
        elif op == 0x44: out.append((op, (bytes(b[i:i + 8]),))); i += 8
        elif op == 0xfc:
            s, i = uleb(b, i)
            if s <= 7: out.append((op, (s,)))
            elif s == 8: d, i = uleb(b, i); i += 1; out.append((op, (s, d)))
            elif s == 9: d, i = uleb(b, i); out.append((op, (s, d)))
            elif s == 10: i += 2; out.append((op, (s,)))
            elif s == 11: i += 1; out.append((op, (s,)))
            else: raise ValueError(f"0xfc {s}")
        else: raise ValueError(f"opcode {op:#x} at {i - 1}")
    assert i == end
    return out

class Module:
    def __init__(self, path):
        self.b = b = open(path, "rb").read(); self.path = path
        self.mem, secs = load_memory(b); self.hdr, rows = pclntab(self.mem)
        self.names = {pc - 0x1000: name for pc, sl, fn, name in rows}
        self.byname = {}
        for pc, sl, fn, name in rows: self.byname.setdefault(name, []).append(pc - 0x1000)
        self.meta = {pc - 0x1000: (sl, fn) for pc, sl, fn, name in rows}
        S = {s["kind"]: s for s in secs if s["kind"] != "custom"}
        # imports
        self.imports = []
        if "import" in S:
            i = S["import"]["offset"]; cnt, i = uleb(b, i)
            for _ in range(cnt):
                n, i = uleb(b, i); mod = b[i:i + n].decode(); i += n; n, i = uleb(b, i); fld = b[i:i + n].decode(); i += n
                kind = b[i]; i += 1
                if kind == 0: _, i = uleb(b, i); self.imports.append(mod + "." + fld)
                elif kind == 1: i += 1; fl, i = uleb(b, i); _, i = uleb(b, i); i = uleb(b, i)[1] if fl & 1 else i
                elif kind == 2: fl, i = uleb(b, i); _, i = uleb(b, i); i = uleb(b, i)[1] if fl & 1 else i
                elif kind == 3: i += 2
        self.nimp = len(self.imports)
        # types
        self.types = []
        i = S["type"]["offset"]; cnt, i = uleb(b, i)
        for _ in range(cnt):
            assert b[i] == 0x60; i += 1; n, i = uleb(b, i); p = bytes(b[i:i + n]); i += n; n, i = uleb(b, i); r = bytes(b[i:i + n]); i += n
            self.types.append((p, r))
        # code bodies
        i = S["code"]["offset"]; cnt, i = uleb(b, i); self.bodies = []
        for _ in range(cnt):
            n, i = uleb(b, i); self.bodies.append((i, i + n)); i += n
        self.data_lo = min(s for s, _ in self.mem.segs); self.data_hi = max(s + len(d) for s, d in self.mem.segs)
        self.nfunc = cnt
    def body(self, idx):
        s, e = self.bodies[idx]; b = self.b
        nl, i = uleb(b, s); locs = []
        for _ in range(nl): c, i = uleb(b, i); locs.append((c, b[i])); i += 1
        return tuple(locs), decode(b, i, e)
    def norm(self, idx):
        locs, ins = self.body(idx); out = []
        for op, imm in ins:
            if op == 0x10:
                t = imm[0]; out.append(("call", self.imports[t] if t < self.nimp else self.names.get(t - self.nimp, f"?{t}")))
            elif op == 0x11: out.append(("call_indirect", self.types[imm[0]], imm[1]))
            elif op in (0x41, 0x42):
                v = imm[0]; f = (v >> 16) - 0x1000
                if op == 0x42 and v > 0 and 0 <= f < self.nfunc and (v >> 16) >= 0x1000: out.append(("pc", self.names.get(f, "?"), v & 0xffff))
                elif self.data_lo <= v < 0x10000000: out.append(("const?addr", op, v))   # initialised data and bss lie below the PC base
                else: out.append((op, v))
            else: out.append((op,) + tuple(imm))
        return locs, out

def same(a, b):
    """Compare two normalised bodies. Returns (equal, soft address positions, first difference)."""
    (la, ia), (lb, ib) = a, b
    if la != lb: return False, 0, ("locals", la, lb)
    if len(ia) != len(ib): return False, 0, ("length", len(ia), len(ib))
    soft = 0
    for k, (x, y) in enumerate(zip(ia, ib)):
        if x == y: continue
        cx = x[1:] if x[0] == "const?addr" else x; cy = y[1:] if y[0] == "const?addr" else y
        if cx == cy: continue                      # the same constant, tagged as a possible address in one module only
        if x[0] == "const?addr" and y[0] == "const?addr" and x[1] == y[1]: soft += 1; continue
        return False, soft, (k, x, y)
    return True, soft, None

if __name__ == "__main__":
    if sys.argv[1] == "dump":
        m = Module(sys.argv[2])
        for idx in m.byname[sys.argv[3]]:
            locs, ins = m.norm(idx); print(idx, m.meta[idx], locs, len(ins))
            for x in ins: print("  ", x)
        sys.exit(0)
    if sys.argv[1] == "pair":
        A = Module(sys.argv[2]); B = Module(sys.argv[4]); na, nb = sys.argv[3], sys.argv[5]
        strip = lambda body, pre: (body[0], [tuple(pre.sub("PKG.", x) if isinstance(x, str) else x for x in ins) for ins in body[1]])
        import re
        ra = re.compile(re.escape(na.rsplit(".", 1)[0]) + r"\."); rb = re.compile(re.escape(nb.rsplit(".", 1)[0]) + r"\.")
        ok, soft, diff = same(strip(A.norm(A.byname[na][0]), ra), strip(B.norm(B.byname[nb][0]), rb))
        print(json.dumps({"a": sys.argv[2], "nameA": na, "b": sys.argv[4], "nameB": nb, "equal": ok, "softAddr": soft, "instructions": len(A.norm(A.byname[na][0])[1]), "firstDiff": repr(diff)[:300] if diff else None}))
        sys.exit(0 if ok else 1)
    A = Module(sys.argv[2]); B = Module(sys.argv[3]); pre = sys.argv[4]
    rep = {"a": {"file": sys.argv[2], "sha256": hashlib.sha256(A.b).hexdigest()}, "b": {"file": sys.argv[3], "sha256": hashlib.sha256(B.b).hexdigest()},
           "prefix": pre, "rows": []}
    na = sorted(n for n in A.byname if n.startswith(pre)); nb = set(n for n in B.byname if n.startswith(pre))
    eq = ne = 0
    for n in na:
        if n not in nb: rep["rows"].append({"name": n, "result": "only in a"}); continue
        ia, ib = A.byname[n][0], B.byname[n][0]
        ok, soft, diff = same(A.norm(ia), B.norm(ib))
        sa, ea = A.bodies[ia]; sb, eb = B.bodies[ib]
        row = {"name": n, "result": "equal" if ok else "different", "softAddr": soft, "instructions": len(A.norm(ia)[1]), "bytesA": ea - sa, "bytesB": eb - sb,
               "startLineA": A.meta[ia][0], "startLineB": B.meta[ib][0], "rawEqual": A.b[sa:ea] == B.b[sb:eb]}
        if not ok: row["firstDiff"] = repr(diff)[:400]
        rep["rows"].append(row); eq += ok; ne += not ok
    rep["onlyInB"] = sorted(nb - set(na)); rep["summary"] = {"inA": len(na), "inB": len(nb), "common": eq + ne, "equal": eq, "different": ne}
    json.dump(rep, open(sys.argv[5], "w"), indent=1); print(rep["summary"], "onlyInB", len(rep["onlyInB"]))
    for r in rep["rows"]:
        if r["result"] != "equal": print("  ", r["name"], r["result"], r.get("firstDiff", "")[:200])
