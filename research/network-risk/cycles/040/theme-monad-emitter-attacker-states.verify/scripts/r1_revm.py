#!/usr/bin/env python3
# R1, second engine: anvil 1.5.1 (revm) run locally with no fork. The PoolManager runtime comes from eth_getCode on a
# Monad provider, the pool words from PoolManager.extsload on a Monad provider (raw/pool3783_<block>.json).
# The same scenarios and the same comparison as r1.py.
import sys, json, hashlib
import r1
from vlib import *
A = 'http://127.0.0.1:18545'
def main():
    code = rpc.call('drpc', 'eth_getCode', [PM, BH])['result']
    code2 = rpc.call('ankr', 'eth_getCode', [PM, BH])['result']
    assert code == code2
    open('../raw/poolmanager_runtime_%d.hex' % B, 'w').write(code)
    print('runtime bytes', (len(code) - 2) // 2, 'sha256', hashlib.sha256(bytes.fromhex(code[2:])).hexdigest())
    assert rpc.call(A, 'anvil_setCode', [PM, code]).get('error') is None
    pool = json.load(open('../raw/pool3783_%d.json' % B))
    reqs = [('anvil_setStorageAt', [PM, '0x%064x' % int(k, 16), '0x%064x' % int(v, 16)]) for k, v in pool['storage'].items()]
    for i in range(0, len(reqs), 100):
        r = rpc.batch(A, reqs[i:i+100]); assert r and all('error' not in x for x in r), r
    rpc.call(A, 'evm_mine', [])
    assert rpc.call(A, 'eth_getCode', [PM, 'latest'])['result'] == code
    S = r1.build()
    refs = r1.goref([r for s in S for r in s['ref']]); k = 0
    rows = []; mism = 0; kinds = {}
    for s in S:
        s['refout'] = refs[k:k + len(s['ref'])]; k += len(s['ref'])
        s['exp'], s['note'] = r1.expected(s, s['refout'])
        got, err = run_calls(A, s['calls'], block='latest', overrides=s['overrides'], gas=2_500_000_000)
        kk = kinds.setdefault(s['kind'], [0, 0])
        kk[0] += 1
        if got is None:
            rows.append({'name': s['name'], 'error': err}); mism += 1; print('ERR', s['name'], str(err)[:300]); continue
        bad = r1.compare(s['exp'], got); mism += bool(bad); kk[1] += 0 if bad else 1
        rows.append({'name': s['name'], 'match': not bad, 'badCalls': bad, 'expected': s['exp'], 'refNote': s['note'],
                     'got': [[ok, d if len(d) <= 256 else d[:256] + '...'] for ok, d in got]})
        if bad: print('MISMATCH', s['name'], bad, s['note']); print('  exp', s['exp']); print('  got', got)
    json.dump({'engine': rpc.call(A, 'web3_clientVersion', [])['result'], 'txGas': 2_500_000_000, 'scenarios': len(S), 'mismatches': mism, 'rows': rows},
              open('../out/r1-revm.json', 'w'), indent=1)
    print('revm scenarios', len(S), 'mismatches', mism, kinds)
main()
