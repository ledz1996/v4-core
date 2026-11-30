"""The harness scenario format of hx40.py run in tools/opdiff/pyevm.py: a Python copy of the harness's virtual router
(script of calls inside unlockCallback, the two close-delta steps) and of its virtual token. pyevm.py is used unchanged
except for two textual patches made at import: LOG keeps topics and data, and at every compiled-block start of a
PoolManager frame the whole stack, the memory and the frame number are recorded (BLOCKSTARTS, set by the caller).
This gives the opcode trace that the block chain runs take their entry states from, and a third engine for the dump."""
import sys, os, types
OPD = '/home/user/v4-core/research/network-risk/tools/opdiff'
sys.path.insert(0, OPD)
src = open(os.path.join(OPD, 'pyevm.py')).read()
OLD = "                    for _ in range(op - 0xa0): st.pop()\n                    self.logs += 1\n"
NEW = "                    _tp = [st.pop() for _ in range(op - 0xa0)]\n                    self.logs += 1; self.loglist.append((me, _tp, bytes(mem[off:off + size])))\n"
assert src.count(OLD) == 1
src = src.replace(OLD, NEW)
OLD2 = "            if trace is not None: trace.append((depth, pc, op, tuple(st[-self.trace_stack:]) if self.trace_stack else None))\n"
NEW2 = ("            if pc == 0: self.frameno += 1; _fno = self.frameno; self.frames[_fno] = (code_addr, caller, value, bytes(data), depth)\n"
        "            if self.blockstarts is not None and code_addr == self.pmaddr and pc in self.blockstarts:\n"
        "                self.btrace.append((_fno, pc, tuple(st), bytes(mem) if self.keepmem else None))\n"
        "            if self.optrace is not None and code_addr == self.pmaddr: self.optrace.append((_fno, pc, op, tuple(st[-3:])))\n")
assert src.count(OLD2) == 1
src = src.replace(OLD2, NEW2)
pyevm = types.ModuleType('pyevm40'); pyevm.__file__ = os.path.join(OPD, 'pyevm.py')
exec(compile(src, 'pyevm.py(patched)', 'exec'), pyevm.__dict__)
from evm import keccak
M = (1 << 256) - 1
def w(x): return (x & M).to_bytes(32, 'big')
class PW(pyevm.World):
    def __init__(self, pm, runtime, router, token, storage=None, tok=None, bal=None):
        super().__init__({pm: runtime}, dict(bal or {}))
        self.pmaddr = pm; self.router = router; self.token = token; self.tok = dict(tok or {})
        for k, v in (storage or {}).items(): self.storage[(pm, k)] = v
        self.loglist = []; self.frameno = 0; self.frames = {}; self.blockstarts = None; self.btrace = []; self.keepmem = True; self.optrace = None
        self.steps_out = []
    def snapshot(self): return (dict(self.storage), dict(self.transient), dict(self.balances), self.logs, dict(self.tok))
    def restore(self, snap):
        self.storage, self.transient, self.balances, self.logs, self.tok = snap[0], snap[1], snap[2], snap[3], snap[4]
        del self.loglist[snap[3]:]
    def call(self, caller, to, value, data, static, depth, code_addr=None, storage_addr=None, apparent=None):
        if to == self.pmaddr: return super().call(caller, to, value, data, static, depth, code_addr, storage_addr, apparent)
        snap = self.snapshot()
        if value:
            if self.balances.get(caller, 0) < value: return False, b''
            self.balances[caller] -= value; self.balances[to] = self.balances.get(to, 0) + value
        data = bytes(data)
        if to == self.token: ok, ret = self.token_call(caller, data)
        else: ok, ret = self.router_call(to, data, depth)
        if not ok: self.restore(snap)
        return ok, ret
    def token_call(self, caller, d):
        s = d[:4]
        if s == bytes.fromhex('70a08231'): return True, w(self.tok.get(int.from_bytes(d[4:36], 'big') & ((1 << 160) - 1), 0))
        if s == bytes.fromhex('a9059cbb'):
            to = int.from_bytes(d[4:36], 'big') & ((1 << 160) - 1); v = int.from_bytes(d[36:68], 'big')
            if self.tok.get(caller, 0) < v: return False, b''
            self.tok[caller] = self.tok.get(caller, 0) - v; self.tok[to] = self.tok.get(to, 0) + v
            return True, w(1)
        return False, b''
    def router_call(self, me, d, depth):
        if d[:4] != bytes.fromhex('91dd7346') or len(d) < 68: return True, b''
        off = int.from_bytes(d[4:36], 'big'); o = 4 + off; ln = int.from_bytes(d[o:o + 32], 'big'); sc = d[o + 32:o + 32 + ln]
        i = 0; step = 0
        while i + 64 <= len(sc):
            to = int.from_bytes(sc[i:i + 20], 'big'); val = int.from_bytes(sc[i + 20:i + 52], 'big'); n = int.from_bytes(sc[i + 60:i + 64], 'big')
            i += 64; cd = sc[i:i + n]; i += n
            if to in (0xffff, 0xfffe): self.close(me, cd, step, depth, to == 0xfffe); step += 1; continue
            ok, ret = self.call(me, to, val, cd, False, depth + 1)
            self.steps_out.append(('step', step, 'success' if ok else 'revert', ret.hex())); step += 1
        return True, w(0x20) + w(0)
    def close(self, me, cd, step, depth, clear_exact):
        cur = int.from_bytes(cd[:20], 'big'); slot = keccak(w(me) + w(cur))
        def mk(to, data, v):
            ok, ret = self.call(me, to, v, data, False, depth)
            self.steps_out.append(('close', step, 'success' if ok else 'revert', ret.hex())); return ret
        out = mk(self.pmaddr, bytes.fromhex('f135baaa') + slot, 0)
        if len(out) != 32: return
        d = int.from_bytes(out, 'big')
        if d == 0: return
        if clear_exact: mk(self.pmaddr, bytes.fromhex('80f0b44c') + w(cur) + w(d), 0); return
        if d >> 255:
            need = (-d) & M
            if cur == 0: mk(self.pmaddr, bytes.fromhex('11da60b4'), need)
            else:
                mk(self.pmaddr, bytes.fromhex('a5841194') + w(cur), 0); mk(cur, bytes.fromhex('a9059cbb') + w(self.pmaddr) + w(need), 0)
                mk(self.pmaddr, bytes.fromhex('11da60b4'), 0)
        else: mk(self.pmaddr, bytes.fromhex('156e29f6') + w(me) + w(cur) + w(d), 0)
def run_scenario(pm, runtime, router, token, script_unlock_calldata, storage=None, tok=None, bal=None, blockstarts=None, optrace=False):
    wd = PW(pm, runtime, router, token, storage, tok, bal); wd.blockstarts = blockstarts
    if optrace: wd.optrace = []
    ok, ret = wd.call(router, pm, 0, script_unlock_calldata, False, 0)
    wd.tx = ('success' if ok else 'revert', ret.hex())
    return wd
