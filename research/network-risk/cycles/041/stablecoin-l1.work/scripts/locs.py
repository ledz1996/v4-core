"""Panic locations (file, line, column) that a Rust ELF binary keeps for chosen crates, read from the relocation table
without running the binary. A core::panic::Location is {file ptr, file len, line u32, col u32}; in a PIE its pointer
is an R_*_RELATIVE relocation whose addend is the address of the path string.
usage: locs.py <binary> <out.json> <substring> [<substring> ...]"""
import json, re, struct, subprocess, sys
def sections(path):
    out = {}
    for line in subprocess.run(["readelf", "-S", "-W", path], capture_output=True, text=True).stdout.splitlines():
        m = re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+([0-9a-f]{16})\s+([0-9a-f]+)\s+([0-9a-f]+)", line)
        if m: out[m.group(1)] = (int(m.group(2), 16), int(m.group(3), 16), int(m.group(4), 16))
    return out
def main(path, outp, subs):
    data = open(path, "rb").read(); sec = sections(path)
    ra, ro, rs = sec[".rela.dyn"]
    def v2o(v):
        for a, o, s in sec.values():
            if a and a <= v < a + s: return o + (v - a)
        return None
    def o2v(off):
        for nm, (a, o, s) in sec.items():
            if a and o <= off < o + s and nm not in (".tbss", ".bss", ".relro_padding"): return a + (off - o)
    # strings of interest: every path that contains one of the substrings
    starts = {}
    for sub in subs:
        sb = sub.encode(); i = data.find(sb)
        while i >= 0:
            j = data.rfind(b"/home/", max(0, i - 200), i); e = data.find(b".rs", i, i + 300)
            if j >= 0 and e >= 0 and all(0x21 <= c <= 0x7e for c in data[j:e + 3]):
                v = o2v(j)
                if v is not None: starts[v] = data[j:e + 3].decode()
            i = data.find(sb, i + 1)
    relocs = {}
    for r_off, r_info, r_add in struct.iter_unpack("<QQq", data[ro:ro + rs - rs % 24]):
        if r_add in starts: relocs.setdefault(r_add, []).append(r_off)
    out = []
    for add, offs in relocs.items():
        for r_off in offs:
            fo = v2o(r_off)
            if fo is None: continue
            ln, line, col = struct.unpack_from("<QII", data, fo + 8)
            s = starts[add]
            if 0 < ln <= len(s) + 1 and 0 < line < 100000 and 0 < col < 1000: out.append({"file": s[:ln].rstrip("\0"), "line": line, "col": col})
    out.sort(key=lambda x: (x["file"], x["line"], x["col"]))
    uniq = []
    for x in out:
        if not uniq or uniq[-1] != x: uniq.append(x)
    json.dump(uniq, open(outp, "w"), indent=0); print(len(uniq), "locations")
    return uniq
if __name__ == "__main__":
    for x in main(sys.argv[1], sys.argv[2], sys.argv[3:]): print(x["file"].split("/src/index.crates.io-")[-1].split("git/checkouts/")[-1], x["line"], x["col"])
