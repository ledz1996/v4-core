"""Route C: each network's deployed PoolManager runtime, executed by that network's RPC node through eth_call.
A driver contract (assembled by tools/opdiff/pmdiff.py driver(); it only sequences calls and copies return data) sits in a
state override; in one unlock callback it runs the canary calls, records each return word, and reverts with the record,
so nothing is settled or persisted. Each batch is bracketed by web3_clientVersion. No reference interpreter is used.
Usage: routeC.py <out.json> [seq ...]   (seq in current, tight, tight128)"""
import sys, os, json, hashlib, time
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
import pmdiff as P
from evm import rpc, keccak

EPS = [(4326, 'https://mainnet.megaeth.com/rpc'), (4326, 'https://rpc-megaeth-mainnet.globalstake.io'),
       (999, 'https://rpc.hyperliquid.xyz/evm'), (999, 'https://rpc.purroofgroup.com'), (999, 'https://rpc.hyperlend.finance/archive'),
       (4217, 'https://rpc.mainnet.tempo.xyz'), (5042, 'https://rpc.mainnet.arc.io'), (99901, 'https://rpc.elysium.kinetiq.xyz'),
       (143, 'https://rpc.monad.xyz'), (1, 'https://ethereum-rpc.publicnode.com'), (143, 'https://rpc-mainnet.monadinfra.com'),
       (1, 'https://eth.llamarpc.com')]
N = {n['chainId']: n for n in json.load(open('/home/user/v4-core/research/network-risk/state/networks.json'))['networks']}
w = P.w; MASK = (1 << 256) - 1
C1 = 0x00000000000000000000000000000000ca4a8701
MINP, MAXP = 4295128739, 1461446703485210103287273052203988822378723970342
P0 = 249814948681787730560168832654246943025507189998
L = 111784961187105461123044393390
SEQ = {'current': (3000, -2000, False), 'tight': (0, -((1 << 127) - 1), True), 'tight128': (0, -(1 << 127), True)}


def item(cd): return len(cd).to_bytes(2, 'big') + cd
def i128(b, hi): v = int.from_bytes(b[:16] if hi else b[16:32], 'big'); return v - (1 << 128) if v >> 127 else v
def s24(x): x &= 0xffffff; return x - (1 << 24) if x >> 23 else x


PLANT = int(os.environ.get('PLANT', '0'))


def build(fee, amt, tight):
    k = w(0) + w(C1) + w(fee) + w(32767) + w(0); pid = keccak(k)
    base = int.from_bytes(keccak(pid + w(6)), 'big')
    ext = lambda j: P.S_EXTSLOAD + w((base + j) & MASK)
    snap = [ext(0), ext(1), ext(2), ext(3)]
    calls = [('s1', P.S_INIT + k + w(P0)), ('s2', P.S_MOD + k + w(851942) + w(884709) + w(L) + w(0) + w(0x140) + w(0))] + [('s2.x', c) for c in snap]
    calls += [('s3', P.S_SWAP + k + w(0) + w(amt) + w(MAXP - 1) + w(0x120) + w(0))] + [('s3.x', c) for c in snap]
    calls += [('s4', P.S_DONATE + k + w(1) + w(1) + w(0x100) + w(0))] + [('s4.x', c) for c in snap]
    big = P.S_DONATE + k + w(0) + w(1 << 97) + w(0x100) + w(0)
    if tight: calls += [('s4b', big)] + [('s4b.x', c) for c in snap]
    calls += [('s5', P.S_SWAP + k + w(1) + w(1001 if PLANT == 1 else 1000) + w(MINP + 1) + w(0x120) + w(0))] + [('s5.x', c) for c in snap]
    if not tight: calls += [('s6', big)] + [('s6.x', c) for c in snap]
    return '0x' + pid.hex(), calls, fee


def decode(calls, recs, fee):
    out = {}; i = 0
    W = [d for _, d in recs]; OK = [ok for ok, _ in recs]
    cur = None
    for (tag, _), ok, d in zip(calls, OK, W):
        if not ok: out[tag + '.failed'] = d.hex()[:80]; continue
        if tag == 's1':
            out['s1.initialize.tick'] = str(s24(int.from_bytes(d[:32], 'big'))); out['s1.initialize.sqrtPriceX96'] = str(P0)
        elif not tag.endswith('.x'):
            cur = tag; out[tag + '.callerDelta.amount0'] = str(i128(d, True)); out[tag + '.callerDelta.amount1'] = str(i128(d, False)); j = 0
        else:
            v = int.from_bytes(d[:32], 'big')
            if j == 0:
                out[cur + '.slot0.sqrtPriceX96'] = str(v & ((1 << 160) - 1)); out[cur + '.slot0.tick'] = str(s24(v >> 160)); lpfee = (v >> 208) & 0xffffff
            elif j == 1: out[cur + '.feeGrowthGlobal0X128'] = str(v)
            elif j == 2: out[cur + '.feeGrowthGlobal1X128'] = str(v)
            elif j == 3:
                out[cur + '.liquidity'] = str(v & ((1 << 128) - 1))
                if cur in ('s3', 's5'):  # Swap log fields as PoolManager.sol:241-250 emits them: delta, then result.* that Pool.sol:439-442 stores
                    out[cur + '.log.amount0'] = out[cur + '.callerDelta.amount0']; out[cur + '.log.amount1'] = out[cur + '.callerDelta.amount1']
                    out[cur + '.log.sqrtPriceX96'] = out[cur + '.slot0.sqrtPriceX96']; out[cur + '.log.tick'] = out[cur + '.slot0.tick']
                    out[cur + '.log.liquidity'] = out[cur + '.liquidity']; out[cur + '.log.fee'] = str(lpfee)
            j += 1
    return out


def main():
    outp = sys.argv[1]; seqs = sys.argv[2:] or list(SEQ)
    res = {'endpoints': [], 'byEndpoint': {}}
    eps = [e for e in EPS if not os.environ.get('ONLY') or os.environ['ONLY'] in e[1]]
    for cid, url in eps:
        rec = {'chainId': cid, 'url': url, 'pm': N[cid]['poolManager']}
        try:
            rec['before'] = rpc(url, 'web3_clientVersion', [], timeout=30)
            hb = rpc(url, 'eth_getBlockByNumber', ['latest', False], timeout=30); rec['block'] = int(hb['number'], 16); rec['blockHash'] = hb['hash']
            code = rpc(url, 'eth_getCode', [N[cid]['poolManager'], hb['number']], timeout=60)
            rec['codeSha256'] = hashlib.sha256(bytes.fromhex(code[2:])).hexdigest(); rec['codeLen'] = len(code) // 2 - 1
            P.PM = N[cid]['poolManager']; drv = P.driver()
            rec['seq'] = {}
            for s in seqs:
                pid, calls, fee = build(*SEQ[s])
                data = b''.join(item(c) for _, c in calls) + b'\0\0'
                r = rpc(url, 'eth_call', [{'to': P.DRV, 'data': '0x' + data.hex(), 'gas': hex(25_000_000)}, hb['number'], {P.DRV: {'code': '0x' + drv.hex()}}], timeout=90)
                raw = bytes.fromhex(r[2:])
                d = decode(calls, P.parse(raw), fee)
                d['poolId'] = pid
                rec['seq'][s] = {'calldataSha256': hashlib.sha256(data).hexdigest(), 'returnSha256': hashlib.sha256(raw).hexdigest(), 'returnHex': r, 'values': d}
                time.sleep(0.3)
            rec['after'] = rpc(url, 'web3_clientVersion', [], timeout=30)
        except Exception as e:
            rec['err'] = str(e)[:300]
        res['endpoints'].append(rec)
        print(cid, url.split('/')[2], rec.get('before'), rec.get('after'), rec.get('block'), rec.get('codeLen'), rec.get('err'), flush=True)
    json.dump(res, open(outp, 'w'), indent=1)


if __name__ == '__main__':
    main()
