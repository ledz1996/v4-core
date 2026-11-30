"""Read Go metadata out of a Go-built wasm module: memory image from data segments, build
information, and the runtime function table (pclntab) to name wasm functions. Own code."""
import sys, struct, json
from wasmp import Mod, uleb

def image(m):
    hi = max(off + (e - s) for off, s, e in m.data)
    mem = bytearray(hi)
    for off, s, e in m.data:
        mem[off:off + (e - s)] = m.raw[s:e]
    return mem

def buildinfo(mem):
    i = mem.find(b"\xff Go buildinf:")
    if i < 0:
        # no build information header in this module: read runtime.modinfo (between its two 16 byte
        # sentinels) and the runtime.buildVersion string instead
        a = mem.find(bytes.fromhex("3077af0c9274080241e1c107e6d618e6"))
        b = mem.find(bytes.fromhex("f932433186182072008242104116d8f2"))
        import re
        vs = sorted({x.group(0).decode() for x in re.finditer(rb"go1\.\d+(\.\d+)?(?![\d.])", bytes(mem))})
        return {"offset": a, "header": "absent", "goVersionStrings": vs, "modinfo": bytes(mem[a + 16:b]).decode("utf8", "replace")}
    ptr, flags = mem[i + 14], mem[i + 15]
    out = {"offset": i, "ptrSize": ptr, "flags": flags}
    if flags & 2:
        j = i + 32
        n, j = uleb(mem, j); out["goVersion"] = bytes(mem[j:j + n]).decode(); j += n
        n, j = uleb(mem, j); mod = bytes(mem[j:j + n]); 
        if len(mod) >= 33 and mod[-17] == 10: mod = mod[16:-16]
        out["modinfo"] = mod.decode("utf8", "replace")
    return out

def pclntab(mem):
    """Return list of (defined function index, name) from the Go 1.20+ pclntab."""
    res = None
    start = 0
    while True:
        i = mem.find(b"\xf1\xff\xff\xff\x00\x00", start)
        if i < 0: break
        start = i + 1
        minlc, ptr = mem[i + 6], mem[i + 7]
        if ptr != 8 or minlc != 1: continue
        nfunc, nfiles, textStart, fnOff, cuOff, ftOff, pctOff, plnOff = struct.unpack_from("<8Q", mem, i + 8)
        if nfunc == 0 or nfunc > 10**6: continue
        ft = i + plnOff
        out = []
        ok = True
        for k in range(nfunc):
            entryoff, funcoff = struct.unpack_from("<II", mem, ft + 8 * k)
            f = ft + funcoff
            eo2, nameoff = struct.unpack_from("<Ii", mem, f)
            if eo2 != entryoff: ok = False; break
            n0 = i + fnOff + nameoff
            n1 = mem.index(b"\0", n0)
            out.append((entryoff, bytes(mem[n0:n1]).decode("utf8", "replace")))
        if ok:
            res = {"offset": i, "nfunc": nfunc, "textStart": textStart, "funcs": out}
            break
    return res

if __name__ == "__main__":
    m = Mod(open(sys.argv[1], "rb").read())
    mem = image(m)
    bi = buildinfo(mem)
    print(json.dumps({k: v for k, v in bi.items() if k != "modinfo"}))
    lines = bi["modinfo"].split("\n")
    for l in lines:
        if l.startswith(("path", "mod", "build", "\t")) or "uint256" in l or "go-ethereum" in l or "=>" in l: print("  ", l)
    print("  modinfo lines", len(lines))
    pt = pclntab(mem)
    print("pclntab at", pt["offset"], "nfunc", pt["nfunc"], "textStart", hex(pt["textStart"]), "wasm defined funcs", len(m.funcs), "imports", m.nimpf)
    fs = pt["funcs"]
    assert [e for e, _ in fs] == list(range(0x1000, 0x1000 + len(m.funcs))), "function table is not one entry per wasm function in order"
    print("function table: entry k is 0x1000+k for every defined wasm function")
    u = [(e - 0x1000, n) for e, n in fs if "holiman/uint256" in n]
    print("uint256 funcs", len(u))
    for e, n in u[:0]: print("   ", e, n, m.types[m.funcs[e]], len(m.body(e + m.nimpf)))
    json.dump({"buildinfo": bi, "pclntab_offset": pt["offset"], "nfunc": pt["nfunc"], "textStart": pt["textStart"],
               "funcs": [(e - 0x1000, n) for e, n in fs]}, open(sys.argv[2], "w"))
