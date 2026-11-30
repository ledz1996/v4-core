"""R3, part 2: tools/opdiff/v4math.py against the compiled PoolManager runtime executed by
Ethereum nodes (eth_call with code overrides). Each scenario is one pool with one position
around the current price, then one swap built so that the swap loop of src/libraries/Pool.sol
runs exactly one computeSwapStep. Compared: the tick returned by initialize, the BalanceDelta
of modifyLiquidity and of swap, and slot0 and liquidity read back by extsload.
Usage: python3 r3_swap.py <out.json> <seed> <count> <url> [url ...]"""
import sys, os, json, random, hashlib, concurrent.futures as cf
import pmworld as p
from rpclib import rpc, build, head
sys.path.insert(0, os.path.join(p.ROOT, 'tools', 'opdiff'))
import v4math as m
M = (1 << 256) - 1; I128 = (1 << 127) - 1
T0, T1 = sorted([p.TOK[0], p.TOK[1]])


def sgn(x, bits=256): return x - (1 << bits) if x >> (bits - 1) else x


def scenario(rnd):
    s = rnd.choice([1, 1, 10, 60, 200])
    while True:
        bit = rnd.randrange(40, 216); word = rnd.randrange(-(887272 // s) // 256 + 1, (887272 // s) // 256 - 1)
        c = 256 * word + bit
        if -887000 < c * s < 887000 - s: break
    lo = (c - rnd.randrange(1, min(bit, 30) + 1)) * s; hi = (c + rnd.randrange(1, min(255 - bit, 30) + 1)) * s
    t0 = c * s + rnd.randrange(0, s)
    pa, pb = m.get_sqrt_price_at_tick(t0), m.get_sqrt_price_at_tick(t0 + 1) - 1
    P0 = rnd.choice([pa, pb, rnd.randrange(pa, pb + 1), rnd.randrange(pa, pb + 1)])
    L = rnd.choice([1, 2, 1000, 10 ** 9, 10 ** 18, rnd.getrandbits(rnd.randrange(1, 101)) + 1, rnd.getrandbits(rnd.randrange(60, 101)) + 1])
    fee = rnd.choice([0, 1, 100, 500, 3000, 10000, 500000, 999999, 1000000, rnd.randrange(0, 1000001)])
    zfo = rnd.random() < 0.5; exact_in = rnd.random() < 0.6
    mag = rnd.choice([1, 2, 3, rnd.getrandbits(rnd.randrange(1, 111)) + 1, rnd.getrandbits(rnd.randrange(1, 111)) + 1, rnd.getrandbits(rnd.randrange(1, 60)) + 1])
    amount = -mag if exact_in else mag
    plo, phi = m.get_sqrt_price_at_tick(lo), m.get_sqrt_price_at_tick(hi)
    kind = rnd.random()
    if zfo:
        lim = m.MIN_SQRT_PRICE + 1 if kind < 0.4 or P0 - plo < 2 else rnd.choice([plo + 1, P0 - 1, rnd.randrange(plo + 1, P0), plo])
    else:
        lim = m.MAX_SQRT_PRICE - 1 if kind < 0.4 or phi - P0 < 2 else rnd.choice([phi - 1, P0 + 1, rnd.randrange(P0 + 1, phi), phi])
    return dict(s=s, lo=lo, hi=hi, t0=t0, P0=P0, L=L, fee=fee, zfo=zfo, amount=amount, lim=lim, plo=plo, phi=phi)


def expect(sc):
    """What v4math.py predicts. Returns None for the swap when the loop would need a second step."""
    e = {'tick': m.get_tick_at_sqrt_price(sc['P0'])}
    a0 = m.amount0_delta(sc['P0'], sc['phi'], sc['L'], True); a1 = m.amount1_delta(sc['plo'], sc['P0'], sc['L'], True)
    e['modify'] = None if a0 > I128 or a1 > I128 else ((-a0) & ((1 << 128) - 1)) << 128 | ((-a1) & ((1 << 128) - 1))
    nxt = sc['plo'] if sc['zfo'] else sc['phi']
    target = max(nxt, sc['lim']) if sc['zfo'] else min(nxt, sc['lim'])
    if sc['fee'] >= 10 ** 6 and sc['amount'] > 0: e['swap'] = 'revert'; return e
    try:
        pn, ain, aout, fee = m.compute_swap_step(sc['P0'], target, sc['L'], sc['amount'], sc['fee'])
    except m.Revert:
        e['swap'] = 'revert'; return e
    if sc['amount'] < 0: rem = sc['amount'] + ain + fee; calc = aout
    else: rem = sc['amount'] - aout; calc = -(ain + fee)
    if not (rem == 0 or pn == sc['lim']): e['swap'] = None; return e  # the loop continues into the next range
    spec = sc['amount'] - rem
    d0, d1 = (calc, spec) if sc['zfo'] != (sc['amount'] < 0) else (spec, calc)
    if abs(d0) > I128 or abs(d1) > I128: e['swap'] = 'revert'; return e
    e['swap'] = (d0 & ((1 << 128) - 1)) << 128 | (d1 & ((1 << 128) - 1))
    if pn == nxt: e['tickAfter'] = sc['lo'] - 1 if sc['zfo'] else sc['hi']; e['liqAfter'] = 0
    else: e['tickAfter'] = m.get_tick_at_sqrt_price(pn) if pn != sc['P0'] else e['tick']; e['liqAfter'] = sc['L']
    e['priceAfter'] = pn
    return e


def run(url, blk, sc):
    k = p.key(T0, T1, sc['fee'], sc['s'], 0)
    pid = int.from_bytes(p.keccak(k), 'big'); base = int.from_bytes(p.keccak(p.w(pid) + p.w(6)), 'big')
    items = [(p.PM, p.c_initialize(k, sc['P0']), 0), (p.PM, p.c_modify(k, sc['lo'], sc['hi'], sc['L']), 0),
             (p.PM, p.c_swap(k, sc['zfo'], sc['amount'], sc['lim']), 0), (p.PM, p.c_extsload(base), 0), (p.PM, p.c_extsload(base + 3), 0)]
    data = p.script(items, False)
    ov = {'0x%040x' % a: {'code': '0x' + c.hex()} for a, c in ((p.PM, p.runtime()), (p.DRV, p.driver()))}
    r = rpc(url, 'eth_call', [{'from': '0x%040x' % p.EOA, 'to': '0x%040x' % p.DRV, 'data': '0x' + data.hex()}, hex(blk), ov])
    if 'error' in r: raise RuntimeError(str(r['error'])[:200])
    return p.parse_buffer(bytes.fromhex(r['result'][2:])[32:])


def check(sc, buf):
    e = expect(sc); bad = []; st = {'swapChecked': 0, 'swapSkippedSecondStep': 0, 'swapRevert': 0, 'modifyRevert': 0, 'movedPrice': 0, 'reachedTickPrice': 0}
    (ok_i, r_i), (ok_m, r_m), (ok_s, r_s), (_, r_0), (_, r_l) = buf
    if not ok_i or sgn(int.from_bytes(r_i, 'big')) != e['tick']: bad.append(('initialize tick', r_i.hex(), e['tick']))
    if e['modify'] is None:
        st['modifyRevert'] = 1
        if ok_m: bad.append(('modify should revert', r_m.hex()))
        return bad, st
    if not ok_m or int.from_bytes(r_m[:32], 'big') != e['modify'] or int.from_bytes(r_m[32:64], 'big') != 0: bad.append(('modify delta', r_m.hex(), hex(e['modify'])))
    if e['swap'] is None: st['swapSkippedSecondStep'] = 1; return bad, st
    if e['swap'] == 'revert':
        st['swapRevert'] = 1
        if ok_s: bad.append(('swap should revert', r_s.hex()))
        return bad, st
    st['swapChecked'] = 1
    if not ok_s or int.from_bytes(r_s, 'big') != e['swap']: bad.append(('swap delta', ok_s, r_s.hex(), hex(e['swap'])))
    slot0 = int.from_bytes(r_0, 'big'); price = slot0 & ((1 << 160) - 1); tick = sgn((slot0 >> 160) & 0xffffff, 24)
    if price != e['priceAfter'] or tick != e['tickAfter']: bad.append(('slot0', hex(price), tick, hex(e['priceAfter']), e['tickAfter']))
    if int.from_bytes(r_l, 'big') != e['liqAfter']: bad.append(('liquidity', r_l.hex(), e['liqAfter']))
    st['movedPrice'] = int(e['priceAfter'] != sc['P0']); st['reachedTickPrice'] = int(e['liqAfter'] == 0)
    return bad, st


def main(out, seed, count, urls):
    rnd = random.Random(seed); S = [scenario(rnd) for _ in range(count)]
    rep = {'seed': seed, 'scenarios': count, 'results': []}
    for url in urls:
        b = build(url); blk, bh, _ = head(url)
        tot = {}; bad = []
        with cf.ThreadPoolExecutor(3) as ex:
            for sc, buf in zip(S, ex.map(lambda sc: run(url, blk, sc), S)):
                bd, st = check(sc, buf)
                for k, v in st.items(): tot[k] = tot.get(k, 0) + v
                if bd: bad.append({'scenario': {k: (hex(v) if isinstance(v, int) and abs(v) > 10 ** 9 else v) for k, v in sc.items()}, 'bad': [list(map(str, x)) for x in bd]})
        rep['results'].append({'url': url, 'build': b, 'block': blk, 'blockHash': bh, 'counts': tot, 'mismatchCount': len(bad), 'mismatches': bad[:20]})
        print(url, b, blk, tot, 'mismatches', len(bad), flush=True)
        json.dump(rep, open(out, 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:])
