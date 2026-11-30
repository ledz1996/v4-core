#!/usr/bin/env python3
# The canary sequence of the researcher's defence list, run by the verifier's driver on Monad providers and on local revm,
# with expected words from plain integer arithmetic written here.
import sys, json
from vlib import *
import r1
L0 = 111784961187105461123044393390
key = (0, r1.TOKEN, 3000, 32767, 0); pid = pool_id(key)
p0 = int(r1.goref([{'op': 'sqrtPriceAtTick', 'tick': 851941}])[0]['sqrtPrice'])
calls = [c_initialize(key, p0), c_modify(key, 851942, 884709, L0), c_swap(key, False, -1000, r1.MAXSP - 1)] + state_reads(pid) + \
        [c_donate(key, 1, 1)] + state_reads(pid) + [c_donate(key, 0, 2**97)] + state_reads(pid)
Q128 = 1 << 128
fg1a = 3 * Q128 // L0; fg0b = Q128 // L0; fg1b = fg1a + Q128 // L0; fg1c = fg1b + (2**97 * Q128) // L0
exp = {'mint wei': 28561920818, 'swap delta': (0, -1000), 'slot0': 0x000000000bb80000000cffe62bc2a65a67eeeab9fa06f6d944030e2adeba638c,
       'fg1 after swap': fg1a, 'fg0 after donate(1,1)': fg0b, 'fg1 after donate(1,1)': fg1b, 'fg1 after donate(0,2^97)': fg1c}
print('expected by integer arithmetic:', {k: (hex(v) if k == 'slot0' else v) for k, v in exp.items()})
print('researcher states: fg1 9132240060, fg0 3044080020, fg1 12176320080, fg1 482353733111292689283343979974458187703 ->',
      (fg1a, fg0b, fg1b, fg1c) == (9132240060, 3044080020, 12176320080, 482353733111292689283343979974458187703))
out = {'expected': {k: str(v) for k, v in exp.items()}, 'engines': {}}
for ep, blk, gas in [('ankr', BH, 150_000_000), ('infra', BH, 150_000_000), ('rpc3', BH, 150_000_000), ('http://127.0.0.1:18545', 'latest', 2_000_000_000)]:
    got, err = run_calls(ep, calls, block=blk, gas=gas)
    if got is None: print(ep, 'error', err); continue
    v = [int(d[:64], 16) if d else None for ok, d in got]; oks = [ok for ok, d in got]
    md = sgn(int(got[1][1][:64], 16) >> 128, 128); sd = int(got[2][1], 16)
    obs = {'mint wei': -md, 'swap delta': (sgn(sd >> 128, 128), sgn(sd & (Q128 - 1), 128)), 'slot0': v[3], 'fg1 after swap': v[6],
           'fg0 after donate(1,1)': v[10], 'fg1 after donate(1,1)': v[11], 'fg1 after donate(0,2^97)': v[16]}
    same = obs == exp and all(oks)
    out['engines'][rpc.EP.get(ep, 'anvil 1.5.1 (revm), local, no fork')] = {'allCallsSucceeded': all(oks), 'equalsExpected': same}
    print(ep, 'all calls ok', all(oks), 'equals expected', same)
    if not same: print({k: (obs[k], exp[k]) for k in exp if obs[k] != exp[k]})
json.dump(out, open('../out/canary-check.json', 'w'), indent=1)
