#!/usr/bin/env python3
# R1: the deployed PoolManager on Monad, three attacker calls, against the Go reference.
# usage: r1.py <provider> [<provider> ...]   (writes ../out/r1-<provider>.json)
import sys, json, subprocess, hashlib, random
from vlib import *
TOKEN = 0xee8c0e9f1bffb4eb878d8f15f368a02a35481242
MINSP = 4295128739; MAXSP = 1461446703485210103287273052203988822378723970342
def goref(scs):
    p = subprocess.run(['../out/goref'], input=json.dumps(scs).encode(), capture_output=True)
    if p.returncode: raise SystemExit(p.stderr.decode()[:2000])
    return json.loads(p.stdout)
def pack_slot0(sp, tick, lpfee): return sp | ((tick & 0xffffff) << 160) | (lpfee << 208)
def h64(x): return '%064x' % (x & M256)
POOL = json.load(open('../raw/pool3783_%d.json' % B))
KEY3783 = tuple(int(x, 16) for x in POOL['key'])
def build():
    S = []
    L0 = 111784961187105461123044393390
    sp = lambda t: int(goref([{'op': 'sqrtPriceAtTick', 'tick': t}])[0]['sqrtPrice'])
    def fresh(name, key, init_tick, lo, hi, L, zfo, amount, limit, init_sp=None):
        p0 = init_sp if init_sp is not None else sp(init_tick)
        pid = pool_id(key); ts = key[3]
        calls = [c_initialize(key, p0), c_modify(key, lo, hi, L), c_swap(key, zfo, amount, limit)] + state_reads(pid)
        slot0 = pack_slot0(p0, init_tick, key[2])
        bm = {}
        for t in (lo, hi):
            c = t // ts; bm[c >> 8] = bm.get(c >> 8, 0) | (1 << (c & 0xff))
        liq = L if lo <= init_tick < hi else 0
        ref = [{'op': 'tickAtSqrtPrice', 'sqrtPrice': str(p0)},
               {'op': 'modify', 'slot0': hex(slot0), 'tickLower': lo, 'tickUpper': hi, 'liquidityDelta': str(L)},
               {'op': 'swap', 'slot0': hex(slot0), 'liquidity': str(liq), 'fg0': '0', 'fg1': '0',
                'bitmap': {str(k): hex(v) for k, v in bm.items()}, 'ticks': {str(lo): {'net': str(L)}, str(hi): {'net': str(-L)}},
                'tickSpacing': ts, 'zeroForOne': zfo, 'amountSpecified': str(amount), 'sqrtPriceLimit': str(limit)}]
        S.append({'name': name, 'kind': 'fresh', 'calls': calls, 'ref': ref, 'overrides': None})
    keyB = (0, TOKEN, 3000, 32767, 0)
    amts = [1, 999, 1000, 1001, 2**64, 2**100, 2**126, 2**127 - 1, 2**127, 2**127 + 1, 2**160, 2**255]
    for dL in (-1, 0, 1):
        for a in amts:
            fresh(f'siteB L0{dL:+d} exactIn oneForZero {a}', keyB, 851941, 851942, 884709, L0 + dL, False, -a, MAXSP - 1)
    # far from the threshold, both sides
    for L in (L0 // 2, L0 * 2, 2**100, 2**120, (2**128 - 1) // 56):  # last is the cap of Pool.sol:565-582 at spacing 32767 (56 ticks)
        for a in (1000, 2**127):
            fresh(f'siteB L={L} exactIn oneForZero {a}', keyB, 851941, 851942, 884709, L, False, -a, MAXSP - 1)
    # the price limit inside the wide step, so that the target is the limit
    for lim in (sp(851942) + 2**128 + 12345, sp(851942) + 2**159, sp(884709) - 1):
        fresh(f'siteB L0 limit {lim} amount 1000', keyB, 851941, 851942, 884709, L0, False, -1000, lim)
    # the same branch at tick spacing 1 (one bitmap word ahead) and at spacing 60
    fresh('wide at spacing 1, L=2^107', (0, TOKEN, 3001, 1, 0), 851941, 851942, 852197, 2**107, False, -1000, MAXSP - 1)
    fresh('wide at spacing 60, L=2^110', (0, TOKEN, 3002, 60, 0), 851939, 851940, 866640, 2**110, False, -(2**90), MAXSP - 1)
    # price inside the range: zeroForOne exact input leaves through getAmount1Delta as amountOut (rounding down)
    fresh('wide amountOut, in range, zeroForOne 10^9', (0, TOKEN, 3003, 32767, 0), 868000, 851942, 884709, L0 * 4, True, -(10**9), MINSP + 1)
    fresh('wide amountOut, in range, zeroForOne exactOut 2^100 of currency1', (0, TOKEN, 3003, 32767, 0), 868000, 851942, 884709, L0 * 4, True, 2**100, MINSP + 1)
    # donate in pool 3783
    pid = bytes.fromhex(POOL['poolId'][2:]); ps = pool_slot(pid)
    liq0 = int(POOL['liquidity'], 16); fg0 = int(POOL['fg0'], 16); fg1 = int(POOL['fg1'], 16)
    def donate(name, a0, a1, liq=None, f0=None, f1=None):
        ov = None; sd = {}
        if liq is not None: sd[h64(ps + 3)] = h64(liq)
        if f0 is not None: sd[h64(ps + 1)] = h64(f0)
        if f1 is not None: sd[h64(ps + 2)] = h64(f1)
        if sd: ov = {PM: {'stateDiff': {'0x' + k: '0x' + v for k, v in sd.items()}}}
        calls = [c_donate(KEY3783, a0, a1)] + state_reads(pid)
        ref = [{'op': 'donate', 'liquidity': str(liq if liq is not None else liq0), 'fg0': str(f0 if f0 is not None else fg0),
                'fg1': str(f1 if f1 is not None else fg1), 'amount0': str(a0), 'amount1': str(a1)}]
        S.append({'name': name, 'kind': 'donate', 'calls': calls, 'ref': ref, 'overrides': ov,
                  'liq': liq if liq is not None else liq0})
    for a0, a1 in [(1, 1), (2**64, 1), (0, 1), (1, 0), (2**127 - 1, 2**127 - 1), (2**127, 0), (0, 2**127), (0, 0), (2**255, 1)]:
        donate(f'donate ({a0},{a1}) live liquidity', a0, a1)
    for liq in (1, 2, 3, 2**64 - 1, 2**64, 2**64 + 1, 2**127, 2**128 - 1, 0):
        for a0, a1 in [(1, 1), (2**64, 2**127 - 1), (2**127 - 1, 2**64), (2**128 - 1, 1)]:
            donate(f'donate ({a0},{a1}) liquidity {liq}', a0, a1, liq=liq)
    donate('donate wraps fee growth', 2**127 - 1, 2**127 - 1, liq=1, f0=M256, f1=M256 - 2**255 + 5)
    # exact output in pool 3783
    def exout(name, zfo, amount, limit=None):
        limit = limit if limit is not None else (MINSP + 1 if zfo else MAXSP - 1)
        calls = [c_swap(KEY3783, zfo, amount, limit)] + state_reads(pid)
        ref = [{'op': 'swap', 'slot0': POOL['slot0'], 'liquidity': str(liq0), 'fg0': str(fg0), 'fg1': str(fg1), 'bitmap': POOL['bitmap'],
                'ticks': POOL['ticks'], 'tickSpacing': 1, 'zeroForOne': zfo, 'amountSpecified': str(amount), 'sqrtPriceLimit': str(limit)}]
        S.append({'name': name, 'kind': 'swap3783', 'calls': calls, 'ref': ref, 'overrides': None})
    cur = int(POOL['slot0'], 16) & ((1 << 160) - 1)
    rnd = random.Random(40143)
    amounts = [1, 2, 999, 1000, 1001, 10**6, 10**9, 10**12, 10**15, 10**18, 10**20, 10**21, 10**22, 10**23, 10**24, 10**26, 10**30, 2**100, 2**126, 2**127 - 1, 2**127, 2**200, 2**255 - 1]
    amounts += [rnd.randrange(1, 2**rnd.randrange(8, 100)) for _ in range(12)]
    for zfo in (True, False):
        for a in amounts: exout(f'exactOut zeroForOne={zfo} {a}', zfo, a)
        for f in (2, 1000, 10**6, 10**9):   # price limits close to the current price
            lim = cur - cur // f - 1 if zfo else cur + cur // f + 1
            exout(f'exactOut zeroForOne={zfo} 10^24 limit {lim}', zfo, 10**24, lim)
        # exact input in the same pool for completeness of the comparison harness
        for a in (1, 1000, 10**18, 10**22, 2**127):
            exout(f'exactIn zeroForOne={zfo} {a}', zfo, -a)
    return S
REV = {'mulDiv require': '', 'mulDivRoundingUp overflow': '', 'SafeCastOverflow160': '93dafdf1', 'SafeCastOverflow128': '93dafdf1',
       'SafeCastOverflow256': '93dafdf1', 'SafeCastOverflow liquidity': '93dafdf1', 'PriceOverflow': 'f5c787f1',
       'NotEnoughLiquidity': '4323a555', 'InvalidPriceOrLiquidity': '4f2461b8', 'panic 0x11': '4e487b71' + '%064x' % 0x11,
       'panic 0x12': '4e487b71' + '%064x' % 0x12, 'NoLiquidityToReceiveFees': 'a74f97ab', 'PriceLimitAlreadyExceeded': '7c9c6e8f',
       'PriceLimitOutOfBounds': '9e4d7cc7'}
def expected(s, refout):
    """words the node must return, per call; None means the call must fail"""
    exp = []
    if s['kind'] == 'fresh':
        t, m, sw = refout
        exp.append(h64(t['tick']))
        if 'revert' in m: exp.append(('R', REV[m['revert']])); return exp, 'modify reverts: ' + m['revert']
        exp.append(m['delta'][2:] + h64(0))
        if 'revert' in sw: exp.append(('R', REV[sw['revert']])); return exp, 'swap reverts: ' + sw['revert']
        exp.append(sw['delta'][2:]); exp += [sw['slot0'][2:], sw['liquidity'][2:], sw['fg0'][2:], sw['fg1'][2:]]
        return exp, None
    r = refout[0]
    if 'revert' in r: return [('R', REV[r['revert']])], 'reverts: ' + r['revert']
    if s['kind'] == 'donate':
        pid = bytes.fromhex(POOL['poolId'][2:])
        return [r['delta'][2:], POOL['slot0'][2:].rjust(64, '0'), h64(s['liq']), r['fg0'][2:], r['fg1'][2:]], None
    return [r['delta'][2:], r['slot0'][2:], r['liquidity'][2:], r['fg0'][2:], r['fg1'][2:]], None
def compare(exp, got):
    """returns list of mismatching call indexes"""
    bad = []
    for i, e in enumerate(exp):
        if i >= len(got): bad.append(i); continue
        ok, data = got[i]
        if isinstance(e, (tuple, list)):
            # the call must fail and its revert data must start with the selector the source gives (empty for a bare require)
            if ok != 0 or (data != '' if e[1] == '' else not data.startswith(e[1])): bad.append(i)
            break
        if ok != 1 or data != e: bad.append(i)
    return bad
GAS = None
if __name__ == '__main__':
    if sys.argv[1].startswith('gas='): GAS = int(sys.argv.pop(1)[4:])
    S = build()
    refs = goref([r for s in S for r in s['ref']])
    k = 0
    for s in S:
        s['refout'] = refs[k:k + len(s['ref'])]; k += len(s['ref'])
        s['exp'], s['note'] = expected(s, s['refout'])
    for ep in sys.argv[1:]:
        ver = rpc.call(ep, 'web3_clientVersion', []).get('result')
        hdr = rpc.call(ep, 'eth_getBlockByNumber', [BH, False]).get('result') or {}
        rows = []; mism = 0; errs = 0
        for s in S:
            got, err = run_calls(ep, s['calls'], overrides=s['overrides'], gas=GAS)
            if got is None:
                errs += 1; rows.append({'name': s['name'], 'error': err}); continue
            bad = compare(s['exp'], got)
            mism += bool(bad)
            wide = sum(r.get('wideMulDiv', 0) for r in s['refout'])
            sites = sorted({x for r in s['refout'] for x in (r.get('wideSites') or [])})
            rows.append({'name': s['name'], 'match': not bad, 'badCalls': bad, 'expected': s['exp'], 'refNote': s['note'],
                         'got': [[ok, d if len(d) <= 256 else d[:256] + '...'] for ok, d in got], 'refWideMulDiv': wide, 'wideSites': sites})
        out = {'provider': rpc.EP[ep], 'clientVersion': ver, 'block': B, 'blockHash': hdr.get('hash'), 'scenarios': len(S),
               'mismatches': mism, 'transportErrors': errs, 'rows': rows}
        out['txGas'] = GAS
        json.dump(out, open(f'../out/r1-{ep}.json', 'w'), indent=1)
        kinds = {}
        for s, r in zip(S, rows):
            kk = kinds.setdefault(s['kind'], [0, 0, 0]); kk[0] += 1; kk[1] += 1 if r.get('match') else 0; kk[2] += 1 if 'error' in r else 0
        print(ep, ver, hdr.get('hash'), 'scenarios', len(S), 'mismatches', mism, 'transport errors', errs, kinds)
        for r in rows:
            if 'error' in r: print('  ERR', r['name'], str(r['error'])[:200])
            elif not r['match']: print('  MISMATCH', r['name'], r['badCalls'], r['refNote']); print('    exp', r['expected']); print('    got', r['got'])
