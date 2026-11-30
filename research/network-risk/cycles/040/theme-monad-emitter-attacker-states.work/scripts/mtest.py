import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
t0 = time.time()
import mload40 as ML
print('loaded', round(time.time() - t0, 1))
bm = ML.bm; term = ML.term
for b in [int(x, 16) for x in sys.argv[1:]]:
    t0 = time.time()
    sts = [s for s in ML.STATES if s['b'] == b]
    try:
        tab0 = term.TermModel('Jump', [s for s in sts if s['w'] == 't'][0], {}).m.table()
        res = bm['build_block'](b, {}, tab0)
        gl = term.text_lines(res[1]); lst = bm['block_listing'](b); cb = [l for c_, ls in bm['site_lines'](lst) for l in ls]
        print(hex(b), 'kind', res[5], 'equal', term.strict(gl) == term.strict(cb), len(gl), len(cb), 'per', res[3], round(time.time() - t0, 1))
    except Exception as e:
        print(hex(b), 'ERR', type(e).__name__, str(e)[:300], round(time.time() - t0, 1))
