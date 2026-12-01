"""Must-revert step for the exact-output site SwapMath.sol:102 (getAmount1Delta, amount in, oneForZero): after steps 1-2 of the
current sequence, swap zeroForOne=false with amountSpecified=+(2^127-1) (exact output of currency0). The step toward tick 884709
reaches its target, amountIn there is the wide word (about 2^160), and Pool.sol:455 toInt128 must revert (SafeCastOverflow).
Run by eth_call on every endpoint of routeC.EPS. Usage: routeC_mustrevert.py <out.json>"""
import sys, json, time
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
sys.path.insert(0, '/home/user/v4-core/research/network-risk/cycles/041/theme-canary-values-and-symbolic-bounds.work/scripts')
import pmdiff as P
from evm import rpc, keccak
import routeC as RC
w = P.w
SEL = '0x' + keccak(b'SafeCastOverflow()')[:4].hex()
out = []
for fee in (3000, 0):
    k = w(0) + w(RC.C1) + w(fee) + w(32767) + w(0)
    calls = [P.S_INIT + k + w(RC.P0), P.S_MOD + k + w(851942) + w(884709) + w(RC.L) + w(0) + w(0x140) + w(0),
             P.S_SWAP + k + w(0) + w((1 << 127) - 1) + w(RC.MAXP - 1) + w(0x120) + w(0)]
    data = b''.join(RC.item(c) for c in calls) + b'\0\0'
    for cid, url in RC.EPS:
        rec = {'fee': fee, 'chainId': cid, 'url': url}
        try:
            rec['before'] = rpc(url, 'web3_clientVersion', [], timeout=30)
            hb = rpc(url, 'eth_getBlockByNumber', ['latest', False], timeout=30); rec['block'] = int(hb['number'], 16); rec['blockHash'] = hb['hash']
            P.PM = RC.N[cid]['poolManager']; drv = P.driver()
            r = rpc(url, 'eth_call', [{'to': P.DRV, 'data': '0x' + data.hex(), 'gas': hex(25_000_000)}, hb['number'], {P.DRV: {'code': '0x' + drv.hex()}}], timeout=90)
            recs = P.parse(bytes.fromhex(r[2:]))
            rec['ok'] = [ok for ok, _ in recs]; rec['swapReturn'] = recs[2][1].hex()
            rec['swapRevertedWithSafeCastOverflow'] = recs[2][0] == 0 and recs[2][1][:4].hex() == SEL[2:]
            rec['after'] = rpc(url, 'web3_clientVersion', [], timeout=30)
        except Exception as e:
            rec['err'] = str(e)[:200]
        print(fee, cid, url.split('/')[2], rec.get('ok'), rec.get('swapReturn'), rec.get('swapRevertedWithSafeCastOverflow'), rec.get('err'), flush=True)
        out.append(rec); time.sleep(0.3)
json.dump({'selector': SEL, 'answers': out}, open(sys.argv[1], 'w'), indent=1)
