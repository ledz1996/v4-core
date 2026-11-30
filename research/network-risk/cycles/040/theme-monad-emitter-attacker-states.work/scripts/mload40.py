"""Loads the cycle 33 block machinery (term.py, block.py) read-only, with its function-text cache redirected into this work
directory, and adds the emit entries later cycles wired (cycle 33 task3.py, cycle 34 inl.py/blk.py, cycle 37 blk_de6.py).
Nothing of the Monad package is executed: the emitter functions of the gcc 15.2.0 build are interpreted from objdump text
in the cycle 27 x86 model."""
import sys, os, json, re, types
C = '/home/user/v4-core/research/network-risk/cycles'
C33 = C + '/033/theme-monad-gcc-terminators.work/scripts'
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.dirname(HERE)
MYFN = os.path.join(W, 'out', 'fn'); os.makedirs(MYFN, exist_ok=True)
OUTD = os.path.join(W, 'out', 'model'); os.makedirs(OUTD, exist_ok=True)
sys.path.insert(0, C33)
tsrc = open(C33 + '/term.py').read()
assert tsrc.count("MYFN = os.path.join(W, 'out', 'fn')") == 1
tsrc = tsrc.replace("MYFN = os.path.join(W, 'out', 'fn')", "MYFN = %r" % MYFN)
tsrc = tsrc.replace("os.path.join(HERE, 'faults33.json')", repr(C33 + '/faults33.json'))
_argv0 = list(sys.argv); sys.argv = [sys.argv[0], OUTD, '0']
_t = types.ModuleType('term'); _t.__file__ = C33 + '/term.py'
exec(compile(tsrc, 'term.py', 'exec'), _t.__dict__)
sys.modules['term'] = _t
src = open(C33 + '/block.py').read()
assert src.rstrip().endswith('main()')
src = src.rstrip()[:-len('main()')]
src = src.replace("os.path.join(os.path.dirname(os.path.abspath(__file__)), 'faults33b.json')", "os.path.join(%r, 'faults33b.json')" % C33)
bm = {'__file__': C33 + '/block.py', '__name__': 'bm'}
exec(compile(src, 'block.py', 'exec'), bm)
sys.argv = _argv0
term = bm['term']; ra = bm['ra']; g = bm['g']; Stop = bm['Stop']; allocdrv = bm['allocdrv']; E = bm['E']; helpers = bm['helpers']
pyevm = bm['pyevm']; CODE = bm['CODE']; STATES = bm['STATES']; rs = bm['rs']; x86emu = bm['x86emu']; emdrv = bm['emdrv']
