"""R2: run donate on the live Monad PoolManager by eth_call, with the pool (slot0, feeGrowth0/1,
liquidity) and an eth_call-only caller (build/Probe.runtime.hex) written by state override; compare
delta and the two fee growth words with Python ints from src/libraries/Pool.sol:466-480.
Usage: r2_donate.py <rpc> <out.json> [--fault NAME]"""
import json, sys, random, subprocess, urllib.request, ssl, os
RPC, OUT = sys.argv[1], sys.argv[2]
FAULT = sys.argv[4] if len(sys.argv) > 4 and sys.argv[3] == '--fault' else None
HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = '0x' + open(os.path.join(HERE, '..', 'build', 'Probe.runtime.hex')).read().strip()
PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'; X = '0x00000000000000000000000000000000000d0d0e'
C0, C1, FEE, TS, HOOKS = '0x' + '00'*19 + '01', '0x' + '00'*19 + '02', 0, 60, '0x' + '00'*20
def cast(*a): return subprocess.check_output(['cast', *a], text=True).strip()
POOLID = cast('keccak', cast('abi-encode', 'f(address,address,uint24,int24,address)', C0, C1, str(FEE), str(TS), HOOKS))
BASE = int(cast('keccak', cast('abi-encode', 'f(bytes32,uint256)', POOLID, '6')), 16)
W = lambda x: '0x%064x' % (x % 2**256)
def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, body, {"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as r: return json.load(r)
M = 2**256
def expect(a0, a1, L, g0, g1):
    if L == 0: return ('revert', '0xa74f97ab')                     # NoLiquidityToReceiveFees
    if a0 >= 2**127 or a1 >= 2**127: return ('revert', '0x93dafdf1')  # SafeCastOverflow (toInt128)
    q0 = a0 * 2**128 // L; q1 = a1 * 2**128 // L
    if FAULT == 'div_low_limb_only': q0 = a0 * 2**128 // (L % 2**64 or 1)
    if FAULT == 'no_wrap': g0 = g0 if g0 + q0 >= M else g0  # placeholder replaced below
    n0 = (g0 + q0) % M if a0 else g0; n1 = (g1 + q1) % M if a1 else g1
    if FAULT == 'no_wrap' and a0 and g0 + q0 >= M: n0 = M - 1   # saturating add instead of wrap
    delta = (((-a0) % 2**128) << 128) | ((-a1) % 2**128)
    return ('ok', (W(delta), W(n0), W(n1)))
def run(a0, a1, L, g0, g1):
    don = cast('calldata', 'donate((address,address,uint24,int24,address),uint256,uint256,bytes)',
               f'({C0},{C1},{FEE},{TS},{HOOKS})', str(a0), str(a1), '0x')
    data = cast('calldata', 'run(bytes,bytes32,bytes32)', don, W(BASE + 1), W(BASE + 2))
    sd = {W(BASE): W(2**96 | (0 << 160)), W(BASE + 1): W(g0), W(BASE + 2): W(g1), W(BASE + 3): W(L)}
    r = rpc('eth_call', [{"to": X, "data": data, "gas": "0x1c9c380"}, "latest",
                         {X: {"code": PROBE}, PM: {"stateDiff": sd}}])
    if 'result' in r: return ('unexpected-success', r['result'])
    d = (r.get('error') or {}).get('data') or ''
    if d.startswith('0x' + '0'*62 + 'd0'):
        b = d[2:]; return ('ok', tuple('0x' + b[64*i:64*i+64] for i in (1, 2, 3)))
    return ('revert', d[:10])
rnd = random.Random(41043)
arms = json.load(open(os.path.join(HERE, '..', 'out', 'knuth_arms.json')))
cases = []
for arm, prs in arms.items():
    for a, L in prs: cases.append((arm, int(a, 16), rnd.choice([0, 1, int(a, 16)]), int(L, 16), rnd.randrange(M), rnd.randrange(M)))
edgesL = [1, 2, 3, 2**64 - 1, 2**64, 2**64 + 1, 2**64 + 2**64 - 1, 2**127, 2**127 + 1, 2**128 - 1, 2**128 - 2]
edgesA = [1, 2**64 - 1, 2**64, 2**127 - 1]
for L in edgesL:
    for a in edgesA: cases.append(('edgeLA', a, rnd.choice(edgesA), L, 0, rnd.randrange(M)))
for L in (1, 7, 2**64 + 3, 2**128 - 1):  # fee growth wrap: g + q crosses 2^256, and lands exactly on 0
    a = 2**127 - 1; q = a * 2**128 // L
    cases += [('wrapCarry', a, 0, L, M - 1, 0), ('wrapToZero', a, a, L, M - q, M - q), ('wrapMinus1', a, 0, L, M - q - 1, 0)]
cases += [('zeroLiquidity', 5, 5, 0, 0, 0), ('cast2^127', 2**127, 1, 9, 0, 0), ('amountZeroBoth', 0, 0, 9, 3, 4),
          ('amount1Only', 0, 2**127 - 1, 2**128 - 1, M - 1, M - 1)]
for _ in range(10): cases.append(('random', rnd.randrange(2**127), rnd.randrange(2**127), rnd.randrange(1, 2**128), rnd.randrange(M), rnd.randrange(M)))
res = []
for cls, a0, a1, L, g0, g1 in cases:
    e = expect(a0, a1, L, g0, g1); g = run(a0, a1, L, g0, g1)
    res.append(dict(cls=cls, a0=hex(a0), a1=hex(a1), L=hex(L), g0=hex(g0), g1=hex(g1), expected=e, got=g, match=(e == g)))
mis = [r for r in res if not r['match']]
json.dump({"rpc": RPC, "fault": FAULT, "poolId": POOLID, "n": len(res), "mismatches": len(mis), "cases": res}, open(OUT, 'w'), indent=1)
print(RPC, 'fault', FAULT, 'n', len(res), 'mismatches', len(mis), 'reverts', sum(1 for r in res if r['got'][0] == 'revert'))
for m in mis[:4]: print(' MIS', m['cls'], m['expected'], m['got'])
