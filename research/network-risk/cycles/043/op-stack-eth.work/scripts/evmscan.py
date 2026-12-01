"""Linear disassembly helpers: which opcodes and PUSH4 constants a runtime code holds."""
def disasm(code: bytes):
    i, out = 0, []
    while i < len(code):
        op = code[i]
        if 0x60 <= op <= 0x7F:
            n = op - 0x5F
            out.append((i, op, code[i + 1:i + 1 + n]))
            i += 1 + n
        else:
            out.append((i, op, b""))
            i += 1
    return out

def strip_metadata(code: bytes) -> bytes:
    """Drop a trailing solc CBOR metadata blob when its length word fits; BALANCE bytes inside a hash are not code."""
    if len(code) > 2:
        n = int.from_bytes(code[-2:], "big")
        if 0 < n + 2 <= len(code) and code[-2 - n] in (0xA1, 0xA2, 0xA3, 0xA4):
            return code[:-2 - n]
    return code

def scan(code: bytes):
    body = strip_metadata(code)
    ops = disasm(body)
    sel = {a.hex() for (_, op, a) in ops if op == 0x63}
    opset = {op for (_, op, _) in ops}
    return {
        "len": len(code),
        "hasBalanceOfSelector": "70a08231" in sel,
        "hasTransferSelector": "a9059cbb" in sel,
        "hasTransferFromSelector": "23b872dd" in sel,
        "hasBALANCE": 0x31 in opset,
        "hasSELFBALANCE": 0x47 in opset,
        "hasSELFDESTRUCT": 0xFF in opset,
        "hasDELEGATECALL": 0xF4 in opset,
        "hasCALL": 0xF1 in opset,
        "rawBytesBalanceOf": bytes.fromhex("70a08231") in code,
    }
