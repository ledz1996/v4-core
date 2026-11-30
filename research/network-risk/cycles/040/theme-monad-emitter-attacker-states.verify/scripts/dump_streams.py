# Print the emitted stream text of chain blocks from the verifier's copy of the researcher's model scripts (rcopy/).
import sys, os, json
RC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'rcopy')
sys.path.insert(0, os.path.join(RC, 'scripts'))
import mchain40 as MC
out = {}
for b in [int(x, 16) for x in sys.argv[1:]]:
    P = MC.prepare(b, os.path.join(RC, 'out', 'model', 'tables.json'))
    out[hex(b)] = {'equal': P['equal'], 'gl': P['gl']}
    print('BLOCK', hex(b), 'equal to clang listing', P['equal'], 'lines', len(P['gl']))
    for l in P['gl']: print('   ', l)
json.dump(out, open(os.path.join(os.path.dirname(RC), 'out', 'streams-dump.json'), 'w'), indent=1)
