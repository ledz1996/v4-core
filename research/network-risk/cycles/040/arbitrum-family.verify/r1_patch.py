"""Make a copy of replay.wasm whose only change is extra export entries (functions of the integer
library and the opcode handlers, and the eight globals). Writes the copy and a name map."""
import sys, json, hashlib
from wasmp import Mod
src, meta, dst, mapf = sys.argv[1:5]
raw = open(src, "rb").read()
m = Mod(raw)
funcs = json.load(open(meta))["funcs"]
extra = []; names = {}
for i, n in funcs:
    if "holiman/uint256." in n or "go-ethereum/core/vm.op" in n or "core/vm.(*Stack)" in n or "core/vm.(*Memory)" in n or "core/vm.codeBitmap" in n:
        extra.append((f"f{i}", 0, i + m.nimpf)); names[n] = f"f{i}"
for g in range(m.globals_n):
    extra.append((f"g{g}", 3, g))
out = m.with_exports(extra)
open(dst, "wb").write(out)
# the copy must parse back to the same code and data bytes
m2 = Mod(out)
assert [m2.raw[s:e] for s, e in m2.code] == [raw[s:e] for s, e in m.code]
assert [(o, m2.raw[s:e]) for o, s, e in m2.data] == [(o, raw[s:e]) for o, s, e in m.data]
cs = [x for x in m.secs if x[0] == 10][0]
json.dump({"names": names, "nimpf": m.nimpf, "src_sha256": hashlib.sha256(raw).hexdigest(), "dst_sha256": hashlib.sha256(out).hexdigest(),
           "code_section_sha256": hashlib.sha256(raw[cs[1]:cs[2]]).hexdigest(),
           "imports": [(a, b) for a, b, k, t in m.imports if k == "func"]}, open(mapf, "w"))
print("exports added", len(extra), "copy sha256", hashlib.sha256(out).hexdigest(), "code and data sections byte-identical")
