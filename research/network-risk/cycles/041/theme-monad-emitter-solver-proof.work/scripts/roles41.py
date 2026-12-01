import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import z3, ufs as UF, evmz3 as EV, prove41 as P41
D = json.load(open(sys.argv[1]))
for b in sys.argv[2:]:
    B = D[b]; u = UF.UFs('uf'); S = P41.Setup(B, 'b')
    st0 = z3.Array('st', z3.BitVecSort(256), z3.BitVecSort(256))
    blk = EV.Block(S.word, S.top, u, st0).run(bytes.fromhex(B['body']))
    print('==', b, B['kind'], 'body', B['body'])
    for ix in range(blk.top, S.lo - 1, -1): print('   ', ix, str(z3.simplify(blk.peek(ix))).replace('\n', ' ')[:260])
    for e in blk.events: print('    ev', e[0], str(z3.simplify(e[1]))[:100], '|', str(z3.simplify(e[2])).replace('\n', ' ')[:200])
