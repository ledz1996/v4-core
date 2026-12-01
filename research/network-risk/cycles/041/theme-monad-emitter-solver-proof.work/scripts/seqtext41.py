import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mchain40 as MC
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_st = MC.allocdrv.seqtext
def seqtext(sq):
    tx = _st(sq); print(tx); return tx
MC.allocdrv.seqtext = seqtext
for b in sys.argv[1:]:
    P = MC.prepare(int(b, 16), os.path.join(W, 'out', 'model', 'tables.json'))
    lo = P['e']['min']; top = P['e']['top']
    print('=====', b)
    try: print(MC.run_block(P, [5] * (top - lo + 1), random.Random(1), {}))
    except Exception as e: print('EXC', e)
