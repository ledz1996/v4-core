"""Tiny ABI readers for a dynamic bytes and bytes[] argument at a head offset (written for this unit)."""
def w(d, o): return int.from_bytes(d[o:o + 32], "big")
def dec_bytes(d, head):
    o = w(d, head); n = w(d, o); return d[o + 32:o + 32 + n]
def dec_bytes_array(d, head):
    o = w(d, head); n = w(d, o); base = o + 32; out = []
    for i in range(n):
        p = base + w(d, base + 32 * i); k = w(d, p); out.append(d[p + 32:p + 32 + k])
    return out
