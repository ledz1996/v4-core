"""Static reader of the Go runtime function table (pclntab, Go 1.20+ layout) inside a GOARCH=wasm module.
The data segments are laid into a sparse image of linear memory; nothing is executed.
Output: out/<tag>.gofuncs.tsv with one row per Go function:
  wasm code-section index, entry PC, start line, source file, function name
For GOARCH=wasm the linker sets PC_F = 0x1000 + index of the function in the code section (cmd/link/internal/wasm/asm.go, funcValueOffset); the table stores PC_F."""
import sys, os, struct, bisect
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wasm_read import uleb, sections

class Mem:
    def __init__(self): self.segs = []
    def add(self, off, data): self.segs.append((off, data))
    def done(self):
        self.segs.sort(); self.starts = [s for s, _ in self.segs]
    def read(self, off, n):
        out = bytearray()
        while n > 0:
            i = bisect.bisect_right(self.starts, off) - 1
            if i >= 0 and off < self.segs[i][0] + len(self.segs[i][1]):
                s, d = self.segs[i]; take = min(n, s + len(d) - off); out += d[off - s:off - s + take]
            else:
                nxt = self.starts[i + 1] if i + 1 < len(self.starts) else off + n
                take = min(n, nxt - off); out += b"\0" * take
            off += take; n -= take
        return bytes(out)
    def u32(self, off): return struct.unpack("<I", self.read(off, 4))[0]
    def i32(self, off): return struct.unpack("<i", self.read(off, 4))[0]
    def u64(self, off): return struct.unpack("<Q", self.read(off, 8))[0]
    def cstr(self, off):
        out = bytearray()
        while True:
            c = self.read(off, 64); k = c.find(b"\0")
            if k >= 0: out += c[:k]; return out.decode("utf8", "replace")
            out += c; off += 64
    def find(self, pat):
        for s, d in self.segs:
            k = d.find(pat)
            if k >= 0: return s + k
        return -1

def sleb(b, i):
    r = 0; s = 0
    while True:
        x = b[i]; i += 1; r |= (x & 0x7f) << s; s += 7
        if x < 0x80:
            if x & 0x40: r -= 1 << s
            return r, i

def load_memory(b):
    ver, secs = sections(b); mem = Mem()
    d = [s for s in secs if s["kind"] == "data"][0]
    i = d["offset"]; cnt, i = uleb(b, i)
    for _ in range(cnt):
        flag, i = uleb(b, i); assert flag == 0, "only active segments of memory 0 are handled"
        op = b[i]; assert op in (0x41, 0x42); off, i = sleb(b, i + 1); assert b[i] == 0x0b; i += 1
        n, i = uleb(b, i); mem.add(off, b[i:i + n]); i += n
    mem.done(); return mem, secs

def pclntab(mem):
    base = mem.find(b"\xf1\xff\xff\xff\x00\x00\x01\x08")
    assert base >= 0, "pclntab magic for go1.20+, minLC 1, ptrSize 8 not found"
    nfunc = mem.u64(base + 8); nfiles = mem.u64(base + 16); text = mem.u64(base + 24)
    funcname = base + mem.u64(base + 32); cutab = base + mem.u64(base + 40); filetab = base + mem.u64(base + 48)
    pctab = base + mem.u64(base + 56); pcln = base + mem.u64(base + 64)
    ft = mem.read(pcln, 8 * (nfunc + 1)); rows = []
    for k in range(nfunc):
        entryoff, funcoff = struct.unpack_from("<II", ft, 8 * k)
        f = mem.read(pcln + funcoff, 44)
        (eo, nameoff, args, deferret, pcsp, pcfile, pcl, npcdata, cuoff, startline) = struct.unpack_from("<IiiIIIIIIi", f, 0)
        name = mem.cstr(funcname + nameoff)
        fname = ""
        if pcfile and cuoff != 0xffffffff:
            p = mem.read(pctab + pcfile, 10); uv, _ = uleb(p, 0)
            val = -1 + ((uv >> 1) ^ -(uv & 1))
            fo = mem.u32(cutab + 4 * (cuoff + val))
            if fo != 0xffffffff: fname = mem.cstr(filetab + fo)
        pc = text + entryoff
        rows.append((pc, startline, fname, name))
    return {"base": base, "nfunc": nfunc, "nfiles": nfiles, "textStart": text}, rows

if __name__ == "__main__":
    path, outdir, tag = sys.argv[1:4]
    b = open(path, "rb").read(); mem, secs = load_memory(b)
    hdr, rows = pclntab(mem)
    with open(os.path.join(outdir, tag + ".gofuncs.tsv"), "w") as f:
        for pc, sl, fn, name in rows:
            idx = pc - 0x1000
            f.write(f"{idx}\t{pc:#x}\t{sl}\t{fn}\t{name}\n")
    print(hdr, "rows", len(rows))
