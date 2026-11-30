# Read every tick bitmap word and tick record of one pool at block B through PoolManager.extsload(bytes32[]).
import sys, json, hashlib
from vlib import *
def extsload_many(ep, slots, block=BH):
    out = []
    for i in range(0, len(slots), 400):
        chunk = slots[i:i+400]
        data = bytes.fromhex(SEL['extsloadN']) + w(0x20) + w(len(chunk)) + b''.join(w(s) for s in chunk)
        r = rpc.call(ep, 'eth_call', [{'to': PM, 'data': '0x' + data.hex()}, block])
        if 'result' not in r: raise SystemExit(f'{ep} {r}')
        b = bytes.fromhex(r['result'][2:]); n = int.from_bytes(b[32:64], 'big'); assert n == len(chunk)
        out += [int.from_bytes(b[64+32*j:96+32*j], 'big') for j in range(n)]
    return out
def read_pool(ep, key, block=BH):
    pid = pool_id(key); sp = key[3]
    lo = (-887272 // sp) >> 8; hi = (887272 // sp) >> 8
    wps = list(range(lo, hi + 1))
    words = extsload_many(ep, [bitmap_slot(pid, wp) for wp in wps], block)
    bitmap = {wp: v for wp, v in zip(wps, words) if v}
    ticks = []
    for wp, v in bitmap.items():
        for bit in range(256):
            if v >> bit & 1: ticks.append((wp * 256 + bit) * sp)
    slots = []
    for t in ticks: slots += [tick_slot(pid, t) + k for k in range(3)]
    tw = extsload_many(ep, slots, block) if slots else []
    s = pool_slot(pid)
    st = extsload_many(ep, [s, s + 1, s + 2, s + 3], block)
    tinfo = {}
    for i, t in enumerate(ticks):
        g = tw[3*i]; net = sgn(g >> 128, 128); gross = g & ((1 << 128) - 1)
        tinfo[t] = {'gross': gross, 'net': net, 'fgo0': tw[3*i+1], 'fgo1': tw[3*i+2], 'raw': [tw[3*i], tw[3*i+1], tw[3*i+2]]}
    storage = {}
    for k, v in zip([s, s + 1, s + 2, s + 3], st):
        if v: storage[hex(k)] = hex(v)
    for wp, v in bitmap.items(): storage[hex(bitmap_slot(pid, wp))] = hex(v)
    for i, t in enumerate(ticks):
        for k in range(3):
            if tw[3*i+k]: storage[hex(tick_slot(pid, t) + k)] = hex(tw[3*i+k])
    return {'poolId': '0x' + pid.hex(), 'key': [hex(x) for x in key], 'block': block, 'slot0': hex(st[0]), 'fg0': hex(st[1]), 'fg1': hex(st[2]),
            'liquidity': hex(st[3]), 'bitmap': {str(k): hex(v) for k, v in bitmap.items()},
            'ticks': {str(t): {'net': str(v['net']), 'gross': str(v['gross'])} for t, v in tinfo.items()}, 'storage': storage}
if __name__ == '__main__':
    key = (0, 0xee8c0e9f1bffb4eb878d8f15f368a02a35481242, 500, 1, 0)
    a = read_pool(sys.argv[1], key); b = read_pool(sys.argv[2], key)
    print('providers agree on every word:', a == b, '| nonzero storage words (state, bitmap, ticks):', len(a['storage']), '| ticks:', len(a['ticks']), '| bitmap words:', len(a['bitmap']))
    json.dump(a, open('../raw/pool3783_' + str(B) + '.json', 'w'), indent=1)
    print(sorted(int(t) for t in a['ticks']))
