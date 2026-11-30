import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mchain40 as MC, hx40 as H
term = MC.term
for b in [int(x, 16) for x in sys.argv[1:]]:
    P = MC.prepare(b, os.path.join(H.W, 'out', 'model', 'tables.json'))
    a, c = term.strict(P['gl']), term.strict(P['cb'])
    print('==', hex(b), 'equal', P['equal'], len(a), len(c))
    for i, (x, y) in enumerate(zip(a, c)):
        if x != y: print('   line', i, '| gcc:', x, '| clang:', y, '| raw gcc:', P['gl'][i], '| raw clang:', P['cb'][i])
