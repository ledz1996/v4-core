import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mchain40 as MC, hx40 as H
for b in [int(x, 16) for x in sys.argv[1:]]:
    P = MC.prepare(b, os.path.join(H.W, 'out', 'model', 'tables.json'))
    print('==', hex(b), P['kind'], 'equal', P['equal'], 'e.top', P['e']['top'], 'min', P['e']['min'], 't.top', P['t']['top'], 'delta', P['t']['delta'], 'entry elems', [(el['i'], [k for k in el if k in ('so', 'gen', 'avx', 'lit')]) for el in P['e']['elems']])
    k = 0
    for pc, kd, n in P['per']:
        print('  --', pc, kd)
        for l in P['gl'][k:k + n]: print('      ', l)
        k += n
