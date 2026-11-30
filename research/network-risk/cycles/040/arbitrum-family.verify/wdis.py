"""Instruction boundary decoder for wasm function bodies (MVP plus the 0xFC prefix). Own code.
decode(body) -> list of (offset_in_body, opcode, immediate_bytes_len)."""
from wasmp import uleb
def _skip_leb(b, i):
    while b[i] & 0x80: i += 1
    return i + 1
def decode(b):
    n, i = uleb(b, 0)          # local declarations
    for _ in range(n):
        c, i = uleb(b, i); i += 1
    out = []
    while i < len(b):
        s = i; o = b[i]; i += 1
        if o in (0x02, 0x03, 0x04):                     # block, loop, if: blocktype
            if b[i] in (0x40, 0x7f, 0x7e, 0x7d, 0x7c): i += 1
            else: i = _skip_leb(b, i)
        elif o in (0x0c, 0x0d, 0x10, 0x20, 0x21, 0x22, 0x23, 0x24, 0x41, 0x42, 0xd0, 0xd2): i = _skip_leb(b, i)
        elif o == 0x0e:
            c, i = uleb(b, i)
            for _ in range(c + 1): i = _skip_leb(b, i)
        elif o == 0x11: i = _skip_leb(b, i); i = _skip_leb(b, i)
        elif 0x28 <= o <= 0x3e: i = _skip_leb(b, i); i = _skip_leb(b, i)
        elif o in (0x3f, 0x40): i += 1
        elif o == 0x43: i += 4
        elif o == 0x44: i += 8
        elif o == 0xfc:
            sub, i = uleb(b, i)
            if sub in (8,): i = _skip_leb(b, i); i += 1
            elif sub in (9, 13): i = _skip_leb(b, i)
            elif sub == 10: i += 2
            elif sub == 11: i += 1
            elif sub in (12, 14): i = _skip_leb(b, i); i = _skip_leb(b, i)
            elif sub in (15, 16, 17): i = _skip_leb(b, i)
        elif o in (0x00, 0x01, 0x05, 0x0b, 0x0f, 0x1a, 0x1b) or 0x45 <= o <= 0xc4: pass
        else: raise ValueError(f"opcode {o:#x} at {s}")
        out.append((s, o, i - s - 1))
    assert i == len(b) and b[-1] == 0x0b
    return out
