"""Loads tools/opdiff/pyevm.py unchanged except for one in-memory replacement: the word
GAS pushes comes from a list (the values the node pushed) while the list lasts. Used so
that the steps after a GAS stay comparable. The file on disk is not touched."""
import os, sys, types, hashlib
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', 'tools', 'opdiff')
sys.path.insert(0, T)
PATH = os.path.join(T, 'pyevm.py')


def load(mutate=None):
    src = open(PATH).read()
    sha = hashlib.sha256(src.encode()).hexdigest()
    old = "elif op == 0x5a: st.append(10 ** 9)"
    assert src.count(old) == 1
    src = src.replace(old, "elif op == 0x5a: st.append(self.gas_feed.pop(0) if getattr(self, 'gas_feed', None) else 10 ** 9)")
    if mutate: src = mutate(src)
    mod = types.ModuleType('pyevm_feed_copy'); mod.__dict__['__file__'] = PATH
    exec(compile(src, PATH, 'exec'), mod.__dict__)
    return mod, sha
