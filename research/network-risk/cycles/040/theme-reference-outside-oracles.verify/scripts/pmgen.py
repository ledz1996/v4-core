"""Script generator for the PoolManager replications. Written for this verification;
it shares nothing with tools/opdiff/pmdiff*.py or bytecode.py."""
import math, random
from pmworld import *

MIN_P, MAX_P = 4295128739, 1461446703485210103287273052203988822378723970342
MIN_T, MAX_T = -887272, 887272
I128 = (1 << 127) - 1


def price_at(t):  # an approximate square root price near tick t, always inside the valid range
    p = int(math.exp(t * math.log(1.0001) / 2) * (1 << 64)) << 32
    return min(max(p, MIN_P + 1), MAX_P - 1)


def delta_slot(target, cur): return int.from_bytes(keccak(w(target) + w(cur)), 'big')


def gen(seed):
    rnd = random.Random(seed)
    modes = rnd.sample(range(8), 2)
    toks = sorted(TOK[m] for m in modes)
    items = []; pools = []
    for _ in range(rnd.choice((1, 1, 2))):
        c0, c1 = rnd.choice([(0, toks[0]), (0, toks[1]), (toks[0], toks[1]), (toks[0], toks[1])])
        if rnd.random() < 0.04: c0, c1 = c1, c0  # out of order, must be rejected
        hk = rnd.choice([0, 0, 0, 0, HOOK_OK, HOOK_OK, HOOK_SHORT, HOOK_WRONG, HOOK_REVERT, HOOK_DELTA])
        fee = rnd.choice([100, 500, 3000, 10000, 0, 999999, 1000000, 1000001, 0x800000 if hk else 3000])
        sp = rnd.choice([1, 1, 10, 60, 60, 200, 32767, 0, 32768] if rnd.random() < 0.1 else [1, 10, 60, 200])
        t0 = rnd.choice([0, 0, rnd.randrange(-5000, 5000), rnd.randrange(-200000, 200000), rnd.randrange(MIN_T + 1, MAX_T), MIN_T + 5, MAX_T - 5])
        p = price_at(t0)
        if rnd.random() < 0.05: p = rnd.choice([0, MIN_P - 1, MIN_P, MAX_P, MAX_P - 1, (1 << 160) - 1])
        k = key(c0, c1, fee, sp, hk)
        items.append((PM, c_initialize(k, p), 0))
        if rnd.random() < 0.3:
            pf = rnd.choice([0, 1, 500, 1000, 1001]) | (rnd.choice([0, 1, 777, 1000, 1001]) << 12)
            items.append((PM, c_set_protocol_fee(k, pf), 0))
        pools.append({'key': k, 'c0': c0, 'c1': c1, 'sp': max(sp, 1), 'tick': t0, 'pos': []})
    curs = sorted({0, toks[0], toks[1]})
    for _ in range(rnd.randrange(4, 12)):
        pl = rnd.choice(pools); k = pl['key']; sp = pl['sp']; a = rnd.random()
        hd = rnd.choice([b'', b'', b'\x01', bytes(rnd.randrange(256) for _ in range(rnd.choice((31, 32, 33, 100))))])
        if a < 0.28:  # add liquidity
            lo = (pl['tick'] - rnd.randrange(0, 40) * sp) // sp * sp - (0 if rnd.random() < 0.8 else sp * rnd.randrange(1, 300))
            hi = lo + sp * rnd.randrange(1, 80)
            if rnd.random() < 0.15: lo, hi = (MIN_T // sp + (1 if MIN_T % sp else 0)) * sp, (MAX_T // sp) * sp
            if rnd.random() < 0.05: lo, hi = rnd.choice([(hi, lo), (lo, lo), (lo + 1, hi + 1), (MIN_T - sp, hi), (lo, MAX_T + sp)])
            liq = rnd.choice([1, 2, 10 ** 6, 10 ** 12, 10 ** 18, 10 ** 24, rnd.getrandbits(rnd.choice((20, 60, 90, 110))) + 1])
            if rnd.random() < 0.03: liq = rnd.choice([I128, (1 << 127), (1 << 128) - 1, 1 << 200])
            salt = rnd.choice([0, 0, 7])
            pl['pos'].append((lo, hi, liq, salt))
            items.append((PM, c_modify(k, lo, hi, liq, salt, hd), 0))
        elif a < 0.38 and pl['pos']:  # remove
            lo, hi, liq, salt = rnd.choice(pl['pos'])
            amt = rnd.choice([liq, liq // 2 or 1, 1, liq + 1])
            items.append((PM, c_modify(k, lo, hi, -amt, salt, hd), 0))
        elif a < 0.62:  # swap
            zfo = rnd.random() < 0.5
            mag = rnd.choice([1, 2, 1000, 10 ** 6, 10 ** 12, 10 ** 18, 10 ** 22, rnd.getrandbits(rnd.choice((16, 40, 70, 100, 126))) + 1])
            amt = -mag if rnd.random() < 0.6 else mag
            if rnd.random() < 0.03: amt = rnd.choice([0, -(1 << 127), (1 << 127), -(1 << 255), (1 << 255) - 1])
            cur_p = price_at(pl['tick'])
            lim = rnd.choice([MIN_P + 1 if zfo else MAX_P - 1, price_at(pl['tick'] + (-1 if zfo else 1) * rnd.randrange(1, 3000)),
                              price_at(pl['tick'] + (-1 if zfo else 1) * rnd.randrange(1, 60))])
            if rnd.random() < 0.05: lim = rnd.choice([MIN_P, MAX_P, cur_p, 0, MIN_P - 1, MAX_P + 1])
            items.append((PM, c_swap(k, zfo, amt, lim, hd), 0))
        elif a < 0.68:
            items.append((PM, c_donate(k, rnd.choice([0, 1, 10 ** 9, rnd.getrandbits(100)]), rnd.choice([0, 1, 10 ** 9, rnd.getrandbits(100)]), hd), 0))
        elif a < 0.76:
            c = rnd.choice(curs); amt = rnd.choice([0, 1, 10 ** 6, 10 ** 15, I128, I128 + 1, 1 << 200])
            items.append((PM, c_take(c, rnd.choice([SINK, DRV, EOA]), amt), 0))
        elif a < 0.84:
            c = rnd.choice(curs)
            if c == 0:
                if rnd.random() < 0.7: items.append((PM, c_sync(0), 0))
                items.append((PM, c_settle() if rnd.random() < 0.8 else c_settle_for(SINK), rnd.choice([0, 1, 10 ** 15, 10 ** 18])))
            else:
                items.append((PM, c_sync(c), 0))
                if rnd.random() < 0.85: items.append((c, t_mint(PM, rnd.choice([0, 1, 10 ** 12, 10 ** 20])), 0))
                items.append((PM, c_settle(), 0 if rnd.random() < 0.85 else 5))
        elif a < 0.90:
            c = rnd.choice(curs); amt = rnd.choice([1, 10 ** 9, I128, I128 + 1])
            items.append((PM, c_mint(rnd.choice([DRV, SINK]), c, amt), 0))
            if rnd.random() < 0.7: items.append((PM, c_burn(DRV, c, rnd.choice([amt, amt // 2, amt + 1])), 0))
            if rnd.random() < 0.3: items.append((PM, c_claim_transfer(SINK, c, 1), 0))
        elif a < 0.93:
            c = rnd.choice(curs); items.append((PM, c_clear(c, rnd.choice([0, 1, 10 ** 9, 1 << 130])), 0))
        elif a < 0.96:
            items.append((PM, c_unlock(b'\x00' * 32), 0))
        elif a < 0.98:
            items.append((PM, c_collect(SINK, rnd.choice(curs), rnd.choice([0, 1, 10 ** 30])), 0))
        else:
            items.append((PM, c_update_fee(k, 3000), 0))
        if rnd.random() < 0.25:
            items.append((PM, c_exttload(rnd.choice([0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b, SLOT_UNLOCKED, SLOT_RESERVES, SLOT_CURRENCY])), 0))
        if rnd.random() < 0.15:
            pid = int.from_bytes(keccak(k), 'big'); base = int.from_bytes(keccak(w(pid) + w(6)), 'big')
            items.append((PM, c_extsload(base + rnd.choice([0, 1, 2, 3])), 0))
    probes = [(PM, c_exttload(delta_slot(DRV, c)), 0) for c in curs]
    return {'seed': seed, 'items': items, 'curs': curs, 'probes': probes, 'hookSlots': {0: rnd.choice([0, 0, 5, M - 4, 10 ** 30]), 1: rnd.choice([0, 0, 9, M - 8]), 2: rnd.choice([0, 0, 3, M - 2])}}


def settlement(curs, deltas):
    """Items that bring each of the driver's deltas to zero. deltas: signed, as the PoolManager stores them."""
    out = []
    for c, d in zip(curs, deltas):
        if d < 0:
            if c == 0: out += [(PM, c_sync(0), 0), (PM, c_settle(), -d)] if -d < (1 << 80) else []
            else: out += [(PM, c_sync(c), 0), (c, t_mint(PM, -d), 0), (PM, c_settle(), 0)]
        elif d > 0:
            out.append((PM, c_take(c, SINK, d), 0))
    return out
