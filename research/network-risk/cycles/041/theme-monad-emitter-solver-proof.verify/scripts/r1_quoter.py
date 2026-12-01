"""R1: drive the deployed Monad PoolManager through the deployed V4 Quoter (exact-input oneForZero)
on a pool written by eth_call state override, with (L, D) chosen so getAmount1Delta takes the wide
mulDiv branch (L*D >= 2^256). Compare the returned amountOut with Python big-int math written from
SqrtPriceMath.sol / SwapMath.sol. Usage: r1_quoter.py <rpc> <outfile> [--fault NAME]"""
import json, sys, random, subprocess, urllib.request, ssl, hashlib
RPC, OUT = sys.argv[1], sys.argv[2]
FAULT = sys.argv[4] if len(sys.argv) > 4 and sys.argv[3] == '--fault' else None
PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'; QUOTER = '0xa222dd357a9076d1091ed6aa2e16c9742dd26891'
MAXP = 1461446703485210103287273052203988822378723970342; MINP = 4295128739
C0, C1, FEE, TS, HOOKS = '0x' + '00'*19 + '01', '0x' + '00'*19 + '02', 0, 32767, '0x' + '00'*20
def cast(*a): return subprocess.check_output(['cast', *a], text=True).strip()
POOLID = cast('keccak', cast('abi-encode', 'f(address,address,uint24,int24,address)', C0, C1, str(FEE), str(TS), HOOKS))
BASE = int(cast('keccak', cast('abi-encode', 'f(bytes32,uint256)', POOLID, '6')), 16)
def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, body, {"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as r: return json.load(r)
# independent source math (python ints), SqrtPriceMath.sol:58-66 (add=true, amount<=2^160), :188-210, SwapMath.sol:63-87
def amount1_wide(L, D):
    v = L * D // 2**96 + (1 if (L * D) % 2**96 else 0)   # getAmount1Delta roundUp, SqrtPriceMath.sol:250-252
    if FAULT == 'drop_high_limb': v = ((L * D) % 2**256) // 2**96 + (1 if (L*D) % 2**96 else 0)
    if FAULT == 'no_borrow_prod1':  # prod1 computed without the lt() borrow
        p0 = (L*D) % 2**256; mm = (L*D) % (2**256-1); p1 = (mm - p0) % 2**256
        v = ((p1 * 2**256 + p0) // 2**96) + (1 if (L*D) % 2**96 else 0)
    return v
def expect(P, L, amt):
    tgt = MAXP - 1
    ain = amount1_wide(L, tgt - P)
    if amt >= ain:  # would jump to target
        nxt = tgt
    else:
        nxt = P + (amt << 96) // L
        if nxt >= 2**160: return ('revert', None)
    out = ((L << 96) * (nxt - P) // nxt) // P
    if out >= 2**127: return ('revert', None)
    return ('ok', out)
def slot0(P, tick): return (P) | ((tick & 0xffffff) << 160)  # protocolFee 0, lpFee 0
SEL = cast('sig', 'quoteExactInputSingle(((address,address,uint24,int24,address),bool,uint128,bytes))')
def quote(P, L, amt):
    data = cast('calldata', 'quoteExactInputSingle(((address,address,uint24,int24,address),bool,uint128,bytes))',
                f'(({C0},{C1},{FEE},{TS},{HOOKS}),false,{amt},0x)')
    sd = {hex(BASE): '0x%064x' % slot0(P, 1), hex(BASE + 3): '0x%064x' % L}
    sd = {'0x%064x' % int(k, 16): v for k, v in sd.items()}
    r = rpc('eth_call', [{"to": QUOTER, "data": data, "gas": "0x2faf080"}, "latest", {PM: {"stateDiff": sd}}])
    if 'result' in r: return ('ok', int(r['result'][2:66], 16))
    return ('revert', r.get('error'))
rnd = random.Random(41041)
cases = []
def add(cls, L, D, amt=None):
    if not (2**96 <= L < 2**128): return
    P = MAXP - 1 - D
    if P < 2**96 or P >= MAXP - 1: return
    if amt is None: amt = rnd.choice([1, 2**64 + 1, rnd.randrange(1, 2**127), 2**127 - 1])
    cases.append(dict(cls=cls, L=L, D=D, P=P, amt=amt, wide=(L*D >= 2**256), prodLowLimb=hex((L*D) % 2**256),
                      mmLtP0=((L*D) % (2**256-1)) < ((L*D) % 2**256), rem96=(L*D) % 2**96))
for _ in range(6):
    L = rnd.randrange(2**127, 2**128)
    for H in (1, 2, 3):
        D0 = -(-(H * 2**256) // L)
        for j in range(2): add('lowLimbSmall(H=%d)' % H, L, D0 + j)
        D1 = (H * 2**256) // L
        for j in range(2):
            if H >= 2: add('lowLimbNearMax_prod1Borrow(H=%d)' % H, L, D1 - j)
add('exact2^256', 2**127, 2**129); add('exact2^256', 2**128 - 2**126, (2**256)//(2**128-2**126) + 1)
add('prod1Borrow_constructed', 2**128 - 1, 2 * (2**128 + 1))
add('rem96zero', 2**96 * 3**20, (2**256 // (2**96 * 3**20) + 2**97) // 2**96 * 2**96)
Lm = 2**128 - 1; add('max', Lm, MAXP - 1 - 2**96)
add('narrowControl(L*D<2^256)', 2**127 + 12345, (2**256 - 1) // (2**127 + 12345))
for _ in range(14):
    L = rnd.randrange(2**100, 2**128); D = rnd.randrange(-(-2**256 // L), MAXP - 1 - 2**96); add('random', L, D)
res = []
for c in cases:
    e = expect(c['P'], c['L'], c['amt']); g = quote(c['P'], c['L'], c['amt'])
    c.update(expected=str(e), got=str(g), match=(e[0] == g[0] == 'ok' and e[1] == g[1]) or (e[0] == g[0] == 'revert'))
    res.append({k: (hex(v) if isinstance(v, int) and not isinstance(v, bool) else v) for k, v in c.items()})
mis = [r for r in res if not r['match']]
json.dump({"rpc": RPC, "fault": FAULT, "poolId": POOLID, "n": len(res), "wide": sum(r['wide'] for r in res),
           "mismatches": len(mis), "cases": res}, open(OUT, 'w'), indent=1)
print(RPC, 'fault', FAULT, 'n', len(res), 'wide', sum(r['wide'] for r in res), 'mismatches', len(mis),
      'reverts', sum(1 for r in res if r['got'].startswith("('revert")))
for m in mis[:5]: print(' MIS', m['cls'], m['expected'], m['got'][:150])
