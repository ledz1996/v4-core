"""Token amounts that rest on unconfirmed live words. Principal of each position from (liquidity, range, slot0) with
high-precision decimals (an estimate, relative error below 1e-12, not the contract's rounding), fees owed from the fee growth
words with exact integer arithmetic, ERC-6909 claim balances, and the PoolManager's balance of each currency at the pin."""
import sys, json, collections
from decimal import Decimal, getcontext
sys.path.insert(0, 'scripts')
from rpc import *
getcontext().prec = 60
D = json.load(open('out/taint-versions.json'))
V = D['versions']; logs = json.load(open('raw/pmlogs-A.json'))
CONF = ('log', 'log-via-descendant')
livew = {v['slot']: v for v in V if v['live']}
# pools from Initialize logs
pools = {}
for l in logs:
    if l['topics'][0].startswith('0xdd466e67'):
        d = bytes.fromhex(l['data'][2:])
        pools[l['topics'][1][2:]] = {'c0': '0x' + l['topics'][2][26:], 'c1': '0x' + l['topics'][3][26:], 'fee': int.from_bytes(d[0:32], 'big'),
                                    'ts': int.from_bytes(d[32:64], 'big'), 'hooks': '0x' + d[76:96].hex(), 'block': int(l['blockNumber'], 16)}
bykind = collections.defaultdict(dict)   # kind -> key tuple -> version
for v in livew.values():
    bykind[v['kind'][0]][tuple(v['kind'][1:])] = v
def s24(x): return x - (1 << 24) if x >> 23 else x
for pid, p in pools.items():
    s0 = bykind['slot0'].get((pid,)); w = int(s0['value'], 16) if s0 else 0
    p['sqrtP'] = w & ((1 << 160) - 1); p['tick'] = s24((w >> 160) & 0xffffff); p['slot0class'] = s0['class'] if s0 else None
    lq = bykind['liquidity'].get((pid,)); p['liquidity'] = int(lq['value'], 16) if lq else 0; p['liqclass'] = lq['class'] if lq else None
LN = Decimal('1.0001').ln() / 2
def sqrt_at(t): return (LN * t).exp() * (1 << 96)
def amounts(L, tl, tu, sqrtP, tick):
    a, b, P = sqrt_at(tl), sqrt_at(tu), Decimal(sqrtP)
    if tick < tl: return L * (b - a) / (a * b) * (1 << 96), Decimal(0)
    if tick >= tu: return Decimal(0), L * (b - a) / (1 << 96)
    return L * (b - P) / (P * b) * (1 << 96), L * (P - a) / (1 << 96)
M = 1 << 256
def word(kind, key):
    v = bykind[kind].get(key); return (int(v['value'], 16), v['class']) if v else (0, None)
def fg_inside(pid, tl, tu, tick):
    g0, _ = word('feeGrowthGlobal0', (pid,)); g1, _ = word('feeGrowthGlobal1', (pid,))
    lo0, _ = word('tick.feeGrowthOutside0', (pid, tl)); lo1, _ = word('tick.feeGrowthOutside1', (pid, tl))
    up0, _ = word('tick.feeGrowthOutside0', (pid, tu)); up1, _ = word('tick.feeGrowthOutside1', (pid, tu))
    if tick < tl: return (lo0 - up0) % M, (lo1 - up1) % M
    if tick >= tu: return (up0 - lo0) % M, (up1 - lo1) % M
    return (g0 - lo0 - up0) % M, (g1 - lo1 - up1) % M
tot = collections.defaultdict(lambda: collections.defaultdict(Decimal))
positions = []
for key, v in bykind['position.liquidity'].items():
    pid, pk = key; L = int(v['value'], 16)
    if L == 0 or pid not in pools: continue
    pre = bytes.fromhex(D['posPre'][pk]); owner = '0x' + pre[:20].hex(); tl = s24(int.from_bytes(pre[20:23], 'big')); tu = s24(int.from_bytes(pre[23:26], 'big'))
    p = pools[pid]
    a0, a1 = amounts(L, tl, tu, p['sqrtP'], p['tick'])
    i0, i1 = fg_inside(pid, tl, tu, p['tick'])
    l0, c0 = word('position.feeGrowthInsideLast0', (pid, pk)); l1, c1 = word('position.feeGrowthInsideLast1', (pid, pk))
    f0 = ((i0 - l0) % M) * L >> 128; f1 = ((i1 - l1) % M) * L >> 128
    conf = v['class'] in CONF
    # every word the principal and the fees of this position are computed from
    deps = {'position.liquidity': v['class'], 'slot0': p['slot0class'], 'tickLower.grossNet': word('tick.grossNet', (pid, tl))[1], 'tickUpper.grossNet': word('tick.grossNet', (pid, tu))[1]}
    allconf = all(c in CONF for c in deps.values())
    positions.append({'pool': pid, 'owner': owner, 'tl': tl, 'tu': tu, 'L': L, 'a0': int(a0), 'a1': int(a1), 'f0': f0, 'f1': f1, 'liqClass': v['class'], 'deps': deps, 'allConfirmed': allconf})
    for cur, a, f in ((p['c0'], a0, f0), (p['c1'], a1, f1)):
        tot[cur]['principal_all'] += a; tot[cur]['fees_all'] += f
        if not conf: tot[cur]['principal_liqWordUnconfirmed'] += a
        if not allconf: tot[cur]['principal_anyDepUnconfirmed'] += a; tot[cur]['fees_anyDepUnconfirmed'] += f
for key, v in bykind['erc6909Balance'].items():
    owner, cid = key; cur = '0x' + cid[24:]; amt = int(v['value'], 16)
    tot[cur]['claims_all'] += amt
    if v['class'] not in CONF: tot[cur]['claims_unconfirmed'] += amt
curs = sorted(tot)
# balances, symbols and decimals at the pin from the official endpoint and replica A
def ecall(ep, to, data):
    try: return call(ep, 'eth_call', [{'to': to, 'data': data}, hex(PIN)])
    except Exception as e: return None
meta = {}
for c in curs:
    if int(c, 16) == 0:
        bo = int(call('O', 'eth_getBalance', [PM, hex(PIN)]), 16); ba = int(call('A', 'eth_getBalance', [PM, hex(PIN)]), 16)
        meta[c] = {'symbol': 'HYPE (native)', 'decimals': 18, 'balO': bo, 'balA': ba}; continue
    q = '0x70a08231' + PM[2:].rjust(64, '0')
    bo = ecall('O', c, q); ba = ecall('A', c, q); dec = ecall('A', c, '0x313ce567'); sym = ecall('A', c, '0x95d89b41')
    try:
        sb = bytes.fromhex(sym[2:]); symbol = sb[64:64 + int.from_bytes(sb[32:64], 'big')].decode('utf8', 'replace') if len(sb) >= 96 else sb.rstrip(b'\0').decode('utf8', 'replace')
    except Exception: symbol = '?'
    meta[c] = {'symbol': symbol, 'decimals': int(dec, 16) if dec and len(dec) > 2 else None, 'balO': int(bo, 16) if bo and len(bo) > 2 else None, 'balA': int(ba, 16) if ba and len(ba) > 2 else None}
rows = []
for c in curs:
    m = meta[c]; t = tot[c]
    rows.append({'currency': c, **m, **{k: int(x) for k, x in t.items()}})
out = {'pin': PIN, 'pools': len(pools), 'positionsLive': len(positions), 'positionsAllDepsConfirmed': sum(p['allConfirmed'] for p in positions),
       'positionsLiqWordConfirmed': sum(p['liqClass'] in CONF for p in positions), 'currencies': rows}
json.dump({'summary': out, 'positions': positions, 'pools': pools}, open('out/value.json', 'w'))
print('pools', len(pools), 'positions', len(positions), 'allDepsConfirmed', out['positionsAllDepsConfirmed'], 'liqWordConfirmed', out['positionsLiqWordConfirmed'])
rows.sort(key=lambda r: -(r.get('balO') or 0) / 10 ** (r['decimals'] or 18))
def f(x, d): return f'{x / 10 ** (d or 18):.6g}' if x is not None else 'n/a'
print('balO!=balA:', sum(1 for r in rows if r['balO'] != r['balA']))
for r in rows[:45]:
    d = r['decimals']
    print(r['currency'][:10], (r['symbol'] or '')[:12].ljust(12), 'bal', f(r['balO'], d), 'princ', f(r.get('principal_all', 0), d), 'princUnconfLiq', f(r.get('principal_liqWordUnconfirmed', 0), d),
          'princAnyDep', f(r.get('principal_anyDepUnconfirmed', 0), d), 'fees', f(r.get('fees_all', 0), d), 'claims', f(r.get('claims_all', 0), d), 'claimsUnconf', f(r.get('claims_unconfirmed', 0), d))
