#!/usr/bin/env python3
# One mined exact-output swap replayed by the Go reference from the pool state at the parent block, compared with the Swap
# event in a receipt whose block receipts root is recomputed with the verifier's own trie code.
# usage: r_exout_mined.py <tx> <state provider> <receipt provider> <header provider>
import sys, json, subprocess
sys.path.insert(0, '.')
import rpc, poolstate, r3_receipts as RR
from vlib import *
tx, sp_, rp, hp_ = sys.argv[1:5]
PIDARG = sys.argv[5] if len(sys.argv) > 5 else None
SWP = '0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
key = (0, 0xee8c0e9f1bffb4eb878d8f15f368a02a35481242, 500, 1, 0)
if PIDARG:
    # the pool key from PositionManager.poolKeys(bytes25); it must hash to the pool id and have no hook
    kr = rpc.call(sp_, 'eth_call', [{'to': '0x5b7ec4a94ff9bedb700fb82ab09d5846972f4016', 'data': '0x86b6be7d' + PIDARG[2:52] + '00' * 7}, 'latest'])['result'][2:]
    key = tuple(int(kr[64 * i:64 * i + 64], 16) for i in range(5)); key = (key[0], key[1], key[2], sgn(key[3]), key[4])
    assert '0x' + pool_id(key).hex() == PIDARG and key[4] == 0, 'pool key does not hash to the id or has a hook'
pid = '0x' + pool_id(key).hex()
r = rpc.call(rp, 'eth_getTransactionReceipt', [tx])['result']; blk = int(r['blockNumber'], 16)
rc = rpc.call(rp, 'eth_getBlockReceipts', [hex(blk)], timeout=90)['result']
root = '0x' + RR.root([RR.enc_receipt(x) for x in rc]).hex()
hdr = rpc.call(hp_, 'eth_getBlockByNumber', [hex(blk), False])['result']
mine = [x for x in rc if x['transactionHash'] == tx][0]
ev = [l for l in mine['logs'] if l['address'].lower() == PM and l['topics'][0] == SWP and l['topics'][1] == pid]
before = [l for x in rc if int(x['transactionIndex'], 16) < int(mine['transactionIndex'], 16) for l in x['logs'] if l['address'].lower() == PM and len(l['topics']) > 1 and l['topics'][1] == pid]
w = [int(ev[0]['data'][2 + 64 * i: 66 + 64 * i], 16) for i in range(6)]
a0, a1 = sgn(w[0]), sgn(w[1])
st = poolstate.read_pool(sp_, key, hex(blk - 1))
zfo = a0 < 0
res = {}
for label, amount in (('exactOutput', a1 if zfo else a0), ('exactInput', a0 if zfo else a1)):
    sc = [{'op': 'swap', 'slot0': st['slot0'], 'liquidity': str(int(st['liquidity'], 16)), 'fg0': str(int(st['fg0'], 16)), 'fg1': str(int(st['fg1'], 16)), 'bitmap': st['bitmap'],
           'ticks': st['ticks'], 'tickSpacing': key[3], 'zeroForOne': zfo, 'amountSpecified': str(amount), 'sqrtPriceLimit': str(4295128740 if zfo else 1461446703485210103287273052203988822378723970341)}]
    o = json.loads(subprocess.run(['../out/goref'], input=json.dumps(sc).encode(), capture_output=True).stdout)[0]
    d = int(o['delta'], 16); g0, g1 = sgn(d >> 128, 128), sgn(d & ((1 << 128) - 1), 128); s0 = int(o['slot0'], 16)
    res[label] = {'delta': [g0, g1], 'sqrtPrice': s0 & ((1 << 160) - 1), 'tick': sgn((s0 >> 160) & 0xffffff, 24), 'liquidity': int(o['liquidity'], 16), 'steps': o['steps'],
                  'equalsEvent': [g0, g1, s0 & ((1 << 160) - 1), int(o['liquidity'], 16), sgn((s0 >> 160) & 0xffffff, 24)] == [a0, a1, w[2], w[3], sgn(w[4])]}
out = {'poolKey': [hex(k) for k in key], 'tx': tx, 'block': blk, 'blockHash': hdr['hash'], 'receiptsRootRecomputed': root, 'equalsHeaderOf': {rpc.EP[hp_]: hdr['receiptsRoot'] == root},
       'poolEventsEarlierInBlock': len(before), 'event': {'amount0': a0, 'amount1': a1, 'sqrtPrice': w[2], 'liquidity': w[3], 'tick': sgn(w[4]), 'fee': w[5]}, 'goReplay': res}
print(json.dumps(out, indent=1)); json.dump(out, open('../out/r-exout-mined-%s.json' % tx[:10], 'w'), indent=1)
