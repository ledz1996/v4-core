"""Canary expected values, route 2: the deployed PoolManager bytecode of each network run by that network's RPC node.
Read-only eth_call with a state override of the driver contract only (tools/opdiff/pmdiff.py driver: unlock, run the calls in the
callback, record each result, revert). Nothing is settled or persisted. The answers are compared with route 1 (out/canary-route1.json).
Usage: canary_sim.py <out.json>"""
import sys, os, json, hashlib, time
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
import pmdiff as P
from evm import rpc, keccak
EPS = [(4326, 'https://mainnet.megaeth.com/rpc'), (4326, 'https://rpc-megaeth-mainnet.globalstake.io'), (999, 'https://rpc.hyperliquid.xyz/evm'), (999, 'https://rpc.purroofgroup.com'),
       (999, 'https://rpc.hyperlend.finance/archive'), (4217, 'https://rpc.mainnet.tempo.xyz'), (5042, 'https://rpc.mainnet.arc.io'), (99901, 'https://rpc.elysium.kinetiq.xyz'),
       (143, 'https://rpc.monad.xyz'), (1, 'https://ethereum-rpc.publicnode.com')]
N = {n['chainId']: n for n in json.load(open('/home/user/v4-core/research/network-risk/state/networks.json'))['networks']}
R1 = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'out', 'canary-route1.json')))
w = P.w; MASK = (1 << 256) - 1
C1 = 0x00000000000000000000000000000000ca4a8701
def item(cd): return len(cd).to_bytes(2, 'big') + cd
k = w(0) + w(C1) + w(3000) + w(32767) + w(0); pid = keccak(k)
def pslot(j): return (int.from_bytes(keccak(pid + w(6)), 'big') + j) & MASK
ext = lambda j: P.S_EXTSLOAD + w(pslot(j))
LO, HI, L = R1['tickLower'], R1['tickUpper'], int(R1['liquidityDelta'])
MINP, MAXP = 4295128739, 1461446703485210103287273052203988822378723970342
calls = [P.S_INIT + k + w(int(R1['T1']['sqrtPriceX96'])),
         P.S_MOD + k + w(LO) + w(HI) + w(L) + w(0) + w(0x140) + w(0),
         P.S_SWAP + k + w(0) + w(-2000) + w(MAXP - 1) + w(0x120) + w(0), ext(0), ext(1), ext(2), ext(3),
         P.S_DONATE + k + w(1) + w(1) + w(0x100) + w(0), ext(1), ext(2),
         P.S_SWAP + k + w(1) + w(1000) + w(MINP + 1) + w(0x120) + w(0), ext(0), ext(1), ext(2), ext(3)]
data = b''.join(item(c) for c in calls) + b'\0\0'
drv = P.driver()
def i128(b, hi): v = int.from_bytes(b[:16] if hi else b[16:32], 'big'); return v - (1 << 128) if v >> 127 else v
def s24(x): x &= 0xffffff; return x - (1 << 24) if x >> 23 else x
exp = {'initTick': LO - 1, 'mint': [-int(R1['T2']['amount0Owed']), 0],
       'swap3': [int(R1['T3']['swapLog']['amount0']), int(R1['T3']['swapLog']['amount1'])], 'price3': int(R1['T3']['swapLog']['sqrtPriceX96']),
       'fg0_3': 0, 'fg1_3': int(R1['T3']['feeGrowthGlobal1X128']), 'liq3': L,
       'donate': [-1, -1], 'fg0_4': int(R1['T4']['feeGrowthGlobal0X128']), 'fg1_4': int(R1['T4']['feeGrowthGlobal1X128']),
       'swap5': [int(R1['T5']['swapLog']['amount0']), int(R1['T5']['swapLog']['amount1'])], 'price5': int(R1['T5']['swapLog']['sqrtPriceX96']),
       'fg0_5': int(R1['T5']['feeGrowthGlobal0X128']), 'fg1_5': int(R1['T5']['feeGrowthGlobal1X128']), 'liq5': L}
out = {'poolId': '0x' + pid.hex(), 'currency1': hex(C1), 'calldataSha256': hashlib.sha256(data).hexdigest(), 'route1': exp, 'answers': []}
for cid, url in EPS:
    rec = {'chainId': cid, 'url': url, 'pm': N[cid]['poolManager']}
    try:
        rec['before'] = rpc(url, 'web3_clientVersion', [], timeout=30)
        hb = rpc(url, 'eth_getBlockByNumber', ['latest', False], timeout=30); rec['block'] = int(hb['number'], 16); rec['blockHash'] = hb['hash']
        P.PM = N[cid]['poolManager']; d2 = P.driver()
        r = rpc(url, 'eth_call', [{'to': P.DRV, 'data': '0x' + data.hex(), 'gas': hex(25_000_000)}, hb['number'], {P.DRV: {'code': '0x' + d2.hex()}}], timeout=90)
        recs = P.parse(bytes.fromhex(r[2:]))
        rec['ok'] = [ok for ok, _ in recs]; rec['sha256'] = hashlib.sha256(bytes.fromhex(r[2:])).hexdigest()
        W = [d for _, d in recs]
        I = lambda j: int.from_bytes(W[j][:32], 'big')
        got = {'initTick': s24(I(0)), 'mint': [i128(W[1], True), i128(W[1], False)], 'swap3': [i128(W[2], True), i128(W[2], False)], 'price3': I(3) & ((1 << 160) - 1),
               'fg0_3': I(4), 'fg1_3': I(5), 'liq3': I(6), 'donate': [i128(W[7], True), i128(W[7], False)], 'fg0_4': I(8), 'fg1_4': I(9),
               'swap5': [i128(W[10], True), i128(W[10], False)], 'price5': I(11) & ((1 << 160) - 1), 'fg0_5': I(12), 'fg1_5': I(13), 'liq5': I(14)}
        rec['tick3'] = s24(I(3) >> 160); rec['tick5'] = s24(I(11) >> 160)
        rec['got'] = {a: (str(b) if isinstance(b, int) else b) for a, b in got.items()}
        rec['differsFromRoute1'] = [a for a in exp if got[a] != exp[a]]
        rec['after'] = rpc(url, 'web3_clientVersion', [], timeout=30)
    except Exception as e:
        rec['err'] = str(e)[:300]
    out['answers'].append(rec)
    print(cid, url.split('/')[2], rec.get('before'), rec.get('block'), 'ok', rec.get('ok'), 'differs', rec.get('differsFromRoute1'), rec.get('tick3'), rec.get('tick5'), rec.get('err'), flush=True)
    time.sleep(0.3)
json.dump(out, open(sys.argv[1], 'w'), indent=1)
