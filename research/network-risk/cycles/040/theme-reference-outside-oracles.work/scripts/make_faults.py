"""Write fault-planted copies of tools/opdiff/pyevm.py into build/faults/. Each copy differs from the original in one
opcode. A replacement that does not apply stops the script, so a fault is never silently absent."""
import os, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); SRC = os.path.join(W, '..', '..', '..', 'tools', 'opdiff', 'pyevm.py')
src = open(SRC).read()
F = [
 ('F01', 'MULMOD', 'reduces the product truncated to 256 bits (the high half is lost before the remainder)',
  "elif op == 0x09: a = st.pop(); b = st.pop(); c = st[-1]; st[-1] = (a * b) % c if c else 0",
  "elif op == 0x09: a = st.pop(); b = st.pop(); c = st[-1]; st[-1] = ((a * b) & MASK) % c if c else 0"),
 ('F02', 'SAR', 'fills with zeros (a logical shift)',
  "elif op == 0x1d: a = st.pop(); st[-1] = ref_sar(a, st[-1])",
  "elif op == 0x1d: a = st.pop(); st[-1] = st[-1] >> a if a < 256 else 0"),
 ('F03', 'SIGNEXTEND', 'takes the sign from one byte too high',
  "elif op == 0x0b: a = st.pop(); st[-1] = ref_signextend(a, st[-1])",
  "elif op == 0x0b: a = st.pop(); st[-1] = ref_signextend(a + 1, st[-1])"),
 ('F04', 'TSTORE', 'transient storage is not rolled back when a frame reverts',
  "def restore(self, snap): self.storage, self.transient, self.balances, self.logs = snap",
  "def restore(self, snap): self.storage, _unused, self.balances, self.logs = snap"),
 ('F05', 'JUMPI', 'accepts a 0x5b byte inside PUSH data as a jump destination (JUMP as well, they share the table)',
  "        i += op - 0x5e if 0x60 <= op <= 0x7f else 1\n    return out",
  "        i += 1\n    return out"),
 ('F06', 'SDIV', 'rounds toward negative infinity',
  "elif op == 0x05: a = st.pop(); st[-1] = ref_sdiv(a, st[-1])",
  "elif op == 0x05: a = st.pop(); b = st[-1]; st[-1] = (((a - M if a & SIGN else a) // (b - M if b & SIGN else b)) & MASK) if b else 0"),
 ('F07', 'SMOD', 'result takes the sign of the divisor',
  "elif op == 0x07: a = st.pop(); st[-1] = ref_smod(a, st[-1])",
  "elif op == 0x07: a = st.pop(); b = st[-1]; st[-1] = (((a - M if a & SIGN else a) % (b - M if b & SIGN else b)) & MASK) if b else 0"),
 ('F08', 'BYTE', 'counts the byte index from the least significant end',
  "elif op == 0x1a: a = st.pop(); st[-1] = ref_byte(a, st[-1])",
  "elif op == 0x1a: a = st.pop(); st[-1] = (st[-1] >> (8 * a)) & 0xff if a < 32 else 0"),
 ('F09', 'ADDMOD', 'loses the carry out of bit 255 before the remainder',
  "elif op == 0x08: a = st.pop(); b = st.pop(); c = st[-1]; st[-1] = (a + b) % c if c else 0",
  "elif op == 0x08: a = st.pop(); b = st.pop(); c = st[-1]; st[-1] = ((a + b) & MASK) % c if c else 0"),
 ('F10', 'SHL', 'takes the shift count modulo 256',
  "elif op == 0x1b: a = st.pop(); st[-1] = (st[-1] << a) & MASK if a < 256 else 0",
  "elif op == 0x1b: a = st.pop(); st[-1] = (st[-1] << (a % 256)) & MASK"),
 ('F11', 'SHR', 'takes the shift count modulo 256',
  "elif op == 0x1c: a = st.pop(); st[-1] = st[-1] >> a if a < 256 else 0",
  "elif op == 0x1c: a = st.pop(); st[-1] = st[-1] >> (a % 256)"),
 ('F12', 'SLT', 'compares as unsigned',
  "elif op == 0x12: a = st.pop(); b = st[-1]; st[-1] = int((a - M if a & SIGN else a) < (b - M if b & SIGN else b))",
  "elif op == 0x12: a = st.pop(); b = st[-1]; st[-1] = int(a < b)"),
 ('F13', 'MCOPY', 'copies byte by byte from the low end, so an overlapping copy to a higher address smears',
  "                    if size: mem[d:d + size] = bytes(mem[src:src + size])",
  "                    if size:\n                        for _k in range(size): mem[d + _k] = mem[src + _k]"),
 ('F14', 'TSTORE', 'is allowed inside a static call',
  "                elif op == 0x5d:\n                    if static: raise Halt('write in static context')",
  "                elif op == 0x5d:\n                    if False: raise Halt('write in static context')"),
 ('F15', 'DIV', 'returns all ones for a zero divisor',
  "elif op == 0x04: a = st.pop(); b = st[-1]; st[-1] = a // b if b else 0",
  "elif op == 0x04: a = st.pop(); b = st[-1]; st[-1] = a // b if b else MASK"),
 ('F16', 'RETURNDATACOPY', 'pads with zeros instead of halting when the range passes the end of the return data',
  "                    if off + size > len(rd): raise Halt('return data out of bounds')",
  "                    if False: raise Halt('return data out of bounds')"),
 ('F17', 'SSTORE', 'persistent storage is not rolled back when a frame reverts',
  "def restore(self, snap): self.storage, self.transient, self.balances, self.logs = snap",
  "def restore(self, snap): _unused, self.transient, self.balances, self.logs = snap"),
 ('F18', 'MULMOD', 'wrong only when the modulus is 2^256-1 and the product is a nonzero multiple of it (returns the modulus, the end-around-carry slip)',
  "elif op == 0x09: a = st.pop(); b = st.pop(); c = st[-1]; st[-1] = (a * b) % c if c else 0",
  "elif op == 0x09: a = st.pop(); b = st.pop(); c = st[-1]; st[-1] = ((MASK if (c == MASK and a * b and (a * b) % c == 0) else (a * b) % c) if c else 0)"),
 ('F19', 'CALLDATALOAD', 'reads zero for a word that straddles the end of calldata',
  "off = st.pop(); st.append(int.from_bytes(data[off:off + 32].ljust(32, b'\\0'), 'big') if off < len(data) else 0)",
  "off = st.pop(); st.append(int.from_bytes(data[off:off + 32], 'big') if off + 32 <= len(data) else 0)"),
 ('F20', 'TLOAD', 'transient storage is shared between contracts (the address is left out of the key)',
  "elif op == 0x5c: st.append(self.transient.get((me, st.pop()), 0))",
  "elif op == 0x5c: st.append(next((v for (a_, k_), v in self.transient.items() if k_ == st[-1]), 0)); st.pop(-2)"),
]
out = []
for fid, opn, desc, old, new in F:
    assert src.count(old) == 1, (fid, src.count(old))
    txt = src.replace(old, new)
    if 'M,' not in txt.split('from evm import')[1].split('\n')[0]: pass
    p = os.path.join(W, 'build', 'faults', f'pyevm_{fid}.py'); open(p, 'w').write(txt)
    compile(txt, p, 'exec')
    out.append({'id': fid, 'opcode': opn, 'fault': desc, 'file': os.path.relpath(p, W), 'sha256': hashlib.sha256(txt.encode()).hexdigest()})
json.dump(out, open(os.path.join(W, 'out', 'faults.json'), 'w'), indent=1); print(len(out), 'fault copies written')
