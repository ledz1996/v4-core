"""Minimal WebAssembly binary reader and export patcher, written for this replication.
Reads sections, imports, function types, the function name subsection and code bodies."""
import sys, struct

def uleb(b, i):
    r = 0; s = 0
    while True:
        x = b[i]; i += 1
        r |= (x & 0x7f) << s; s += 7
        if x < 0x80: return r, i

def enc_uleb(n):
    out = bytearray()
    while True:
        x = n & 0x7f; n >>= 7
        if n: out.append(x | 0x80)
        else: out.append(x); return bytes(out)

def name(b, i):
    n, i = uleb(b, i); return b[i:i + n].decode("utf8", "replace"), i + n

class Mod:
    def __init__(self, raw):
        self.raw = raw
        assert raw[:8] == b"\0asm\x01\0\0\0"
        self.secs = []   # (id, start_of_payload, end, header_start)
        i = 8
        while i < len(raw):
            hs = i; sid = raw[i]; i += 1
            n, i = uleb(raw, i)
            self.secs.append((sid, i, i + n, hs)); i += n
        self.types = []; self.imports = []; self.funcs = []; self.exports = []; self.globals_n = 0
        self.code = []; self.fnames = {}; self.custom = {}; self.data = []; self.memimport = None; self.mem = None
        for sid, s, e, hs in self.secs:
            b = raw
            if sid == 1:
                n, i = uleb(b, s)
                for _ in range(n):
                    assert b[i] == 0x60; i += 1
                    pn, i = uleb(b, i); ps = list(b[i:i + pn]); i += pn
                    rn, i = uleb(b, i); rs = list(b[i:i + rn]); i += rn
                    self.types.append((ps, rs))
            elif sid == 2:
                n, i = uleb(b, s)
                for _ in range(n):
                    m, i = name(b, i); f, i = name(b, i); k = b[i]; i += 1
                    if k == 0:
                        t, i = uleb(b, i); self.imports.append((m, f, "func", t))
                    elif k == 1:
                        i += 1; fl, i = uleb(b, i); mn, i = uleb(b, i)
                        if fl & 1: mx, i = uleb(b, i)
                        self.imports.append((m, f, "table", None))
                    elif k == 2:
                        fl, i = uleb(b, i); mn, i = uleb(b, i)
                        if fl & 1: mx, i = uleb(b, i)
                        self.imports.append((m, f, "memory", mn))
                    elif k == 3:
                        i += 2; self.imports.append((m, f, "global", None))
            elif sid == 3:
                n, i = uleb(b, s)
                for _ in range(n):
                    t, i = uleb(b, i); self.funcs.append(t)
            elif sid == 5:
                n, i = uleb(b, s); fl, i = uleb(b, i); mn, i = uleb(b, i); self.mem = (fl, mn)
            elif sid == 6:
                n, i = uleb(b, s); self.globals_n = n; self.globals_raw = b[s:e]
            elif sid == 7:
                n, i = uleb(b, s)
                for _ in range(n):
                    nm, i = name(b, i); k = b[i]; i += 1; idx, i = uleb(b, i); self.exports.append((nm, k, idx))
            elif sid == 8:
                self.start, _ = uleb(b, s)
            elif sid == 10:
                n, i = uleb(b, s)
                for _ in range(n):
                    sz, i = uleb(b, i); self.code.append((i, i + sz)); i += sz
            elif sid == 11:
                n, i = uleb(b, s)
                for _ in range(n):
                    fl, i = uleb(b, i)
                    off = None
                    if fl == 0:
                        assert b[i] == 0x41, hex(b[i]); i += 1
                        # sleb i32
                        r = 0; sh = 0
                        while True:
                            x = b[i]; i += 1; r |= (x & 0x7f) << sh; sh += 7
                            if x < 0x80: break
                        if x & 0x40: r -= 1 << sh
                        assert b[i] == 0x0b; i += 1; off = r
                    elif fl == 2:
                        raise ValueError("memidx data")
                    ln, i = uleb(b, i); self.data.append((off, i, i + ln)); i += ln
            elif sid == 0:
                nm, i = name(b, s); self.custom[nm] = (i, e)
                if nm == "name":
                    while i < e:
                        sub = b[i]; i += 1; ln, i = uleb(b, i); se = i + ln
                        if sub == 1:
                            n, j = uleb(b, i)
                            for _ in range(n):
                                idx, j = uleb(b, j); fn, j = name(b, j); self.fnames[idx] = fn
                        i = se
        self.nimpf = sum(1 for x in self.imports if x[2] == "func")

    def body(self, fidx):
        s, e = self.code[fidx - self.nimpf]; return self.raw[s:e]

    def with_exports(self, extra):
        """Return module bytes equal to the original except for added export entries.
        extra: list of (name, kind, index)."""
        out = bytearray(self.raw[:8])
        for sid, s, e, hs in self.secs:
            if sid == 7:
                n, i = uleb(self.raw, s)
                body = bytearray(enc_uleb(n + len(extra))) + self.raw[i:e]
                for nm, k, idx in extra:
                    nb = nm.encode(); body += enc_uleb(len(nb)) + nb + bytes([k]) + enc_uleb(idx)
                out += bytes([7]) + enc_uleb(len(body)) + body
            else:
                out += self.raw[hs:e]
        return bytes(out)

if __name__ == "__main__":
    m = Mod(open(sys.argv[1], "rb").read())
    print("sections", [(sid, e - s) for sid, s, e, hs in m.secs])
    print("types", len(m.types), "imports", len(m.imports), "funcs", len(m.funcs), "globals", m.globals_n, "exports", m.exports[:20], "names", len(m.fnames), "data segs", len(m.data), "mem", m.mem)
    for x in m.imports: print("  import", x, m.types[x[3]] if x[2] == "func" else "")
    print("custom", {k: v[1] - v[0] for k, v in m.custom.items()})
    print("start" , getattr(m, "start", None))
