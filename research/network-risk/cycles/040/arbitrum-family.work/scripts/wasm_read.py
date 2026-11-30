"""Static reader for replay.wasm. Nothing in the module is executed.
Prints the section table, the custom sections, the function count, and the Go build information found in the data
segments (magic "\\xff Go buildinf:", inline string format of Go 1.18 and later). Writes out/<name>.sections.json and
out/<name>.buildinfo.txt and out/<name>.funcnames.txt (function index, name) from the name section."""
import sys, os, json, hashlib

def uleb(b, i):
    r = 0; s = 0
    while True:
        x = b[i]; i += 1; r |= (x & 0x7f) << s; s += 7
        if x < 0x80: return r, i

SECN = {0: "custom", 1: "type", 2: "import", 3: "function", 4: "table", 5: "memory", 6: "global", 7: "export", 8: "start",
        9: "element", 10: "code", 11: "data", 12: "datacount"}

def sections(b):
    assert b[:4] == b"\0asm", "not a wasm module"
    ver = int.from_bytes(b[4:8], "little"); i = 8; out = []
    while i < len(b):
        sid = b[i]; n, j = uleb(b, i + 1)
        e = {"id": sid, "kind": SECN.get(sid, "?"), "offset": j, "size": n, "sha256": hashlib.sha256(b[j:j + n]).hexdigest()}
        if sid == 0:
            ln, k = uleb(b, j); e["name"] = b[k:k + ln].decode(); e["payloadOffset"] = k + ln; e["payloadSize"] = j + n - (k + ln)
        out.append(e); i = j + n
    assert i == len(b), "trailing bytes"
    return ver, out

def name_section(b, sec):
    i = sec["payloadOffset"]; end = sec["offset"] + sec["size"]; names = {}; module = None
    while i < end:
        sub = b[i]; n, j = uleb(b, i + 1)
        if sub == 0:
            ln, k = uleb(b, j); module = b[k:k + ln].decode()
        elif sub == 1:
            cnt, k = uleb(b, j)
            for _ in range(cnt):
                idx, k = uleb(b, k); ln, k = uleb(b, k); names[idx] = b[k:k + ln].decode("utf8", "replace"); k += ln
        i = j + n
    return module, names

def buildinfo(b):
    m = b.find(b"\xff Go buildinf:")
    if m < 0: return None
    ptr = b[m + 14]; flags = b[m + 15]; res = {"offset": m, "ptrSize": ptr, "flags": flags}
    if flags & 2:
        i = m + 32; n, i = uleb(b, i); res["goVersion"] = b[i:i + n].decode(); i += n
        n, i = uleb(b, i); mod = b[i:i + n]
        if len(mod) >= 33 and mod[-17:-16] == b"\n": mod = mod[16:-16]
        res["modinfo"] = mod.decode("utf8", "replace")
    return res

if __name__ == "__main__":
    path = sys.argv[1]; outdir = sys.argv[2]; tag = sys.argv[3]
    b = open(path, "rb").read()
    ver, secs = sections(b)
    rep = {"file": path, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(), "wasmVersion": ver, "sections": secs}
    for s in secs:
        if s["kind"] in ("type", "import", "function", "table", "memory", "global", "export", "element", "code", "data"):
            s["count"], _ = uleb(b, s["offset"])
    ns = [s for s in secs if s.get("name") == "name"]
    if ns:
        module, names = name_section(b, ns[0]); rep["moduleName"] = module; rep["namedFunctions"] = len(names)
        with open(os.path.join(outdir, tag + ".funcnames.txt"), "w") as f:
            for k in sorted(names): f.write(f"{k}\t{names[k]}\n")
    bi = buildinfo(b); rep["buildinfo"] = {k: v for k, v in (bi or {}).items() if k != "modinfo"}
    if bi and "modinfo" in bi:
        with open(os.path.join(outdir, tag + ".buildinfo.txt"), "w") as f: f.write(bi["goVersion"] + "\n" + bi["modinfo"])
    # imports
    imp = [s for s in secs if s["kind"] == "import"]
    if imp:
        i = imp[0]["offset"]; cnt, i = uleb(b, i); L = []
        for _ in range(cnt):
            n, i = uleb(b, i); mod = b[i:i + n].decode(); i += n; n, i = uleb(b, i); fld = b[i:i + n].decode(); i += n
            kind = b[i]; i += 1
            if kind == 0: _, i = uleb(b, i)
            elif kind == 1: i += 1; fl, i = uleb(b, i); _, i = uleb(b, i); i = uleb(b, i)[1] if fl & 1 else i
            elif kind == 2: fl, i = uleb(b, i); _, i = uleb(b, i); i = uleb(b, i)[1] if fl & 1 else i
            elif kind == 3: i += 2
            L.append([mod, fld, kind])
        rep["imports"] = L
    json.dump(rep, open(os.path.join(outdir, tag + ".sections.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("sections", "imports")}, indent=1))
    for s in secs: print(s["id"], s["kind"], s.get("name", ""), s["offset"], s["size"], s.get("count", ""))
    print("imports", len(rep.get("imports", [])), sorted(set(m for m, _, _ in rep.get("imports", []))))
