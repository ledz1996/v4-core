"""Adapter that lets verify.py replay a transition with tools/opdiff/pyevm.py instead of sevm.py. The two interpreters
share no code (pyevm uses evm.py's helpers and pure Python keccak; sevm has its own helpers and safe-pysha3)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "tools", "opdiff"))
import pyevm

class Missing(Exception): pass

class Adapter:
    def __init__(self, pm, code, pre, balance, norm, missing_exc):
        ad = self; self.pm = pm; self.pre = pre; self.norm = norm; self.extcall = None; self.fault = None; self.wide_mulmod = 0; self.read = set()
        class ND(dict):
            def get(d, key, default=0):
                a, k = key; k = ad.norm(k)
                if dict.__contains__(d, (a, k)): return dict.__getitem__(d, (a, k))
                if a == pm: raise missing_exc(hex(k))
                return default
            def __setitem__(d, key, v):
                a, k = key; k = ad.norm(k)
                if a == pm and not dict.__contains__(d, (a, k)): raise missing_exc(hex(k))
                dict.__setitem__(d, (a, k), v)
        class W(pyevm.World):
            def snapshot(s): return (ND(s.storage), dict(s.transient), dict(s.balances), s.logs)
            def call(s, caller, to, value, data, static, depth, code_addr=None, storage_addr=None, apparent=None):
                if code_addr is not None: raise NotImplementedError("delegatecall")
                if to == pm: return pyevm.World.call(s, caller, to, value, data, static, depth)
                if value and s.balances.get(caller, 0) < value: return False, b""
                return ad.extcall("STATICCALL" if (static and not value) else "CALL", to, value, bytes(data), static)
        self.w = W({pm: code}, {pm: balance})
        st = ND()
        for k, v in pre.items(): dict.__setitem__(st, (pm, k), v)
        self.w.storage = st
    def snap(self): return self.w.snapshot()
    def restore(self, s): self.w.restore(s)
    @property
    def balance(self): return self.w.balances.get(self.pm, 0)
    @balance.setter
    def balance(self, v): self.w.balances[self.pm] = v
    @property
    def transient(self): return self.w.transient
    @transient.setter
    def transient(self, v): self.w.transient = dict(v)
    @property
    def logs(self): return [None] * self.w.logs
    @property
    def steps(self): return self.w.steps
    @property
    def opcount(self): return self.w.ops
    @property
    def written(self):
        return {k: v for (a, k), v in dict.items(self.w.storage) if a == self.pm and self.pre[k] != v}
    def enter(self, caller, value, data, static):
        if value: self.w.balances[caller] = self.w.balances.get(caller, 0) + value
        return self.w.call(caller, self.pm, value, bytes(data), static, 0)
