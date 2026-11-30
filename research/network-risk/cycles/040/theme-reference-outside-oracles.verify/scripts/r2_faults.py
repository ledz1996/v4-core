"""Measures the R2 harness: faults planted one at a time in an in-memory copy of pyevm.py,
each compared with go-ethereum traces fetched once. Reports which planted faults the
comparison catches. Usage: python3 r2_faults.py <out.json> <firstSeed> <seeds>"""
import json, sys, time
import pmgen, pmworld as p, pyevm_feed, r2_trace
from rpclib import rpc, build, head
from r2_probe import overrides

FAULTS = [
    ('SLT compares unsigned', ("elif op == 0x12: a = st.pop(); b = st[-1]; st[-1] = int((a - M if a & SIGN else a) < (b - M if b & SIGN else b))", "elif op == 0x12: a = st.pop(); b = st[-1]; st[-1] = int(a < b)")),
    ('SGT compares unsigned', ("elif op == 0x13: a = st.pop(); b = st[-1]; st[-1] = int((a - M if a & SIGN else a) > (b - M if b & SIGN else b))", "elif op == 0x13: a = st.pop(); b = st[-1]; st[-1] = int(a > b)")),
    ('SIGNEXTEND takes the sign from one bit lower', ("elif op == 0x0b: a = st.pop(); st[-1] = ref_signextend(a, st[-1])", "elif op == 0x0b: a = st.pop(); st[-1] = ref_signextend(a, st[-1]) if a >= 31 or not ((st[-1] >> (8 * a + 6)) & 1) ^ ((st[-1] >> (8 * a + 7)) & 1) else ref_signextend(a, st[-1] ^ (1 << (8 * a + 7)))")),
    ('SAR fills with zero', ("elif op == 0x1d: a = st.pop(); st[-1] = ref_sar(a, st[-1])", "elif op == 0x1d: a = st.pop(); st[-1] = st[-1] >> a if a < 256 else 0")),
    ('MULMOD by 2^256-1 reduces by 2^256', ("elif op == 0x09: a = st.pop(); b = st.pop(); c = st[-1]; st[-1] = (a * b) % c if c else 0", "elif op == 0x09: a = st.pop(); b = st.pop(); c = st[-1]; st[-1] = ((a * b) % (c + (c == MASK)) if c else 0)")),
    ('MULMOD off by the modulus when the product is a multiple of 2^256', ("elif op == 0x09: a = st.pop(); b = st.pop(); c = st[-1]; st[-1] = (a * b) % c if c else 0", "elif op == 0x09: a = st.pop(); b = st.pop(); c = st[-1]; st[-1] = ((a * b) % c if c else 0) if (a * b) & MASK or not a * b else (c - 1)")),
    ('SDIV rounds toward minus infinity', ("elif op == 0x05: a = st.pop(); st[-1] = ref_sdiv(a, st[-1])", "elif op == 0x05: a = st.pop(); b = st[-1]; st[-1] = (((a - M if a & SIGN else a) // (b - M if b & SIGN else b)) & MASK) if b else 0")),
    ('SMOD takes the sign of the divisor', ("elif op == 0x07: a = st.pop(); st[-1] = ref_smod(a, st[-1])", "elif op == 0x07: a = st.pop(); b = st[-1]; st[-1] = (((a - M if a & SIGN else a) % (b - M if b & SIGN else b)) & MASK) if b else 0")),
    ('TSTORE survives a reverted frame', ("def restore(self, snap): self.storage, self.transient, self.balances, self.logs = snap", "def restore(self, snap): self.storage, _, self.balances, self.logs = snap")),
    ('TLOAD ignores the address', ("elif op == 0x5c: st.append(self.transient.get((me, st.pop()), 0))", "elif op == 0x5c: k = st.pop(); st.append(next((v for (a, kk), v in self.transient.items() if kk == k), 0))")),
    ('SSTORE survives a reverted frame', ("def restore(self, snap): self.storage, self.transient, self.balances, self.logs = snap", "def restore(self, snap): _, self.transient, self.balances, self.logs = snap")),
    ('MCOPY copies forward byte by byte', ("if size: mem[d:d + size] = bytes(mem[src:src + size])", "if size:\n                        for _k in range(size): mem[d + _k] = mem[src + _k]")),
    ('BYTE counts from the low end', ("elif op == 0x1a: a = st.pop(); st[-1] = ref_byte(a, st[-1])", "elif op == 0x1a: a = st.pop(); st[-1] = (st[-1] >> (8 * a)) & 0xff if a < 32 else 0")),
    ('SHR by 256 or more wraps the count', ("elif op == 0x1c: a = st.pop(); st[-1] = st[-1] >> a if a < 256 else 0", "elif op == 0x1c: a = st.pop(); st[-1] = st[-1] >> (a % 256)")),
    ('DIV by zero gives all ones', ("elif op == 0x04: a = st.pop(); b = st[-1]; st[-1] = a // b if b else 0", "elif op == 0x04: a = st.pop(); b = st[-1]; st[-1] = a // b if b else MASK")),
    ('JUMPI tests only the low bit', ("if c:\n                        if d not in jd: raise Halt('bad jump')", "if c & 1:\n                        if d not in jd: raise Halt('bad jump')")),
    ('CALLDATALOAD past the end is not zero padded', ("off = st.pop(); st.append(int.from_bytes(data[off:off + 32].ljust(32, b'\\0'), 'big') if off < len(data) else 0)", "off = st.pop(); st.append(int.from_bytes(data[off:off + 32].rjust(32, b'\\0'), 'big') if off < len(data) else 0)")),
    ('RETURNDATACOPY out of bounds does not halt', ("if off + size > len(rd): raise Halt('return data out of bounds')", "pass")),
    ('static call may write', ("if static: raise Halt('write in static context')\n                    k = st.pop(); self.storage[(me, k)] = st.pop()", "k = st.pop(); self.storage[(me, k)] = st.pop()")),
    ('a failed value transfer still runs the callee', ("if self.balances.get(caller, 0) < value: return False, b''", "pass")),
    ('ISZERO of 2^255 is true', ("elif op == 0x15: st[-1] = int(st[-1] == 0)", "elif op == 0x15: st[-1] = int(st[-1] & (SIGN - 1) == 0)")),
    ('SUB borrows wrongly across the 128 bit boundary', ("elif op == 0x03: a = st.pop(); st[-1] = (a - st[-1]) & MASK", "elif op == 0x03: a = st.pop(); b = st[-1]; st[-1] = ((a - b) & MASK) ^ ((1 << 128) if (a & ((1 << 128) - 1)) < (b & ((1 << 128) - 1)) and (a >> 128) == (b >> 128) and a >= b else 0)")),
]


def main(out, first, nseeds):
    base, sha = pyevm_feed.load()
    blk, bh, _ = head(r2_trace.GETH); gb = build(r2_trace.GETH)
    cases = []
    seed = first
    while len(cases) < 2 * nseeds:
        g = pmgen.gen(seed); seed += 1
        dry = p.script(g['items'] + g['probes'], False)
        W, ok, ret = r2_trace.py_run(base, g, dry, trace=False)
        if W.steps > 30000: continue
        buf = p.parse_buffer(ret[32:]); deltas = [int.from_bytes(b[-32:], 'big') for _, b in buf[-len(g['curs']):]]
        deltas = [d - (1 << 256) if d >> 255 else d for d in deltas]
        for data in (dry, p.script(g['items'] + pmgen.settlement(g['curs'], deltas), True)):
            tx = {'from': '0x%040x' % p.EOA, 'to': '0x%040x' % p.DRV, 'data': '0x' + data.hex()}
            r = rpc(r2_trace.GETH, 'debug_traceCall', [tx, hex(blk), {'stateOverrides': overrides(g), 'disableStorage': True}], timeout=240)
            sl = r['result']['structLogs']
            feed = [int(sl[i + 1]['stack'][-1], 16) for i, l in enumerate(sl[:-1]) if l['op'] == 'GAS']
            logs = [hash((l['depth'], l['pc'], l['op'], tuple(int(x, 16) for x in l.get('stack') or []))) for l in sl]
            cases.append((g, data, logs, bytes.fromhex(r['result']['returnValue'].removeprefix('0x')), feed)); del r, sl; time.sleep(0.3)

    def diverges(mod):
        n = 0
        for g, data, logs, rv, feed in cases:
            try:
                W, ok, ret = r2_trace.py_run(mod, g, data, feed, max_steps=len(logs) + 2000)
                tr = [hash((d + 1, pc, mod.NAMES.get(op, '?'), tuple(st))) for d, pc, op, st in W.trace]
                del W
                if tr != logs or ret != rv: n += 1
            except Exception:  # noqa
                n += 1
        return n
    rep = {'geth': gb, 'block': blk, 'blockHash': bh, 'cases': len(cases), 'steps': sum(len(c[2]) for c in cases), 'unmutatedDiverging': diverges(base), 'faults': []}
    for name, (old, new) in FAULTS:
        def mut(src, old=old, new=new):
            assert src.count(old) == 1, old
            return src.replace(old, new)
        mod, _ = pyevm_feed.load(mut)
        k = diverges(mod)
        rep['faults'].append({'fault': name, 'casesDiverging': k, 'caught': k > 0}); print(name, k, flush=True)
    rep['caught'] = sum(f['caught'] for f in rep['faults']); rep['planted'] = len(FAULTS)
    json.dump(rep, open(out, 'w'), indent=1); print(rep['caught'], 'of', rep['planted'], 'unmutated diverging', rep['unmutatedDiverging'])


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
