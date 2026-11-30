"""Donate logs of the deployed PoolManager on one network, read-only eth_getLogs, newest blocks first, adaptive range.
The Donate topic is the PUSH32 constant in front of LOG3 at pc 10310 of the runtime (not computed by this review's keccak).
With WIDE=1 it also reads Swap and Initialize logs and keeps the count and the largest sqrtPriceX96 seen (bound for site B:
liquidity < 2^128, so no step can have liquidity * price difference >= 2^256 unless a price >= 2^128 occurs).
Usage: donate_scan.py <chainId> [url]   env: DEADLINE_S, WIDE, LO (lowest block to read)"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = {n['chainId']: n for n in json.load(open('/home/user/v4-core/research/network-risk/state/networks.json'))['networks']}
cid = int(sys.argv[1]); net = N[cid]; url = sys.argv[2] if len(sys.argv) > 2 else net['rpc']; pm = net['poolManager']
rt = bytes.fromhex(json.load(open('/home/user/v4-core/research/network-risk/build/PoolManager.json'))['runtime'])
assert rt[10310] == 0x7f and rt[10347] == 0xa3
TD = '0x' + rt[10311:10343].hex()
TS = '0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
TI = '0xdd466e674ea557f56295e2d0218a125ea4b4f0f6f3307b95f85e6110838d6438'
assert bytes.fromhex(TS[2:]) in rt and bytes.fromhex(TI[2:]) in rt
wide = os.environ.get('WIDE') == '1'
deadline = time.time() + float(os.environ.get('DEADLINE_S', '1200'))
out = {'chainId': cid, 'name': net['name'], 'url': url, 'pm': pm, 'donateTopic': TD, 'before': None}
tag = os.environ.get('TAG', '')
outp = os.path.join(W, 'out', 'donate-%d%s.json' % (cid, tag))
try:
    out['before'] = rpc(url, 'web3_clientVersion', [], 30, 3)
    hb = rpc(url, 'eth_getBlockByNumber', ['latest', False], 30, 3); head = int(hb['number'], 16)
    out.update(head=head, headHash=hb['hash'])
    # deployment block by bisection on eth_getCode, where the endpoint keeps old state
    lo = int(os.environ.get('LO', '-1')); out['deployBlockMethod'] = 'given' if lo >= 0 else None
    if lo < 0:
        try:
            a, b = 0, head
            if rpc(url, 'eth_getCode', [pm, hex(1)], 30, 2) not in ('0x', None): a = b = 1
            while a < b:
                m = (a + b) // 2
                c = rpc(url, 'eth_getCode', [pm, hex(m)], 30, 2)
                if c and c != '0x': b = m
                else: a = m + 1
            lo = a; out['deployBlockMethod'] = 'bisection on eth_getCode'
        except Exception as e:
            lo = 0; out['deployBlockMethod'] = 'unknown, old state not served: ' + str(e)[:120]
    out['lo'] = lo
    hi = {'n': 0, 'pools': set(), 'ex': []}
    rng = int(os.environ.get('RNG', '2000000')); e = head; q = 0; errs = 0; don = []; nsw = 0; nin = 0; mx = 0; mxl = None; lasterr = None
    topics = [[TD, TS, TI]] if wide else [TD]
    while e >= lo:
        if time.time() > deadline: out['stoppedAtDeadline'] = True; break
        b = max(lo, e - rng + 1)
        try:
            logs = rpc(url, 'eth_getLogs', [{'address': pm, 'topics': topics, 'fromBlock': hex(b), 'toBlock': hex(e)}], 90, 2); q += 1
        except Exception as ex:
            lasterr = str(ex)[:200]
            if '429' in lasterr or 'Too Many' in lasterr or 'timed out' in lasterr:
                waits = out.get('rateLimitWaits', 0) + 1; out['rateLimitWaits'] = waits
                if waits < 200: time.sleep(min(20, 2 + waits)); continue
            if '403' in lasterr: out['stoppedOnError'] = 'refused: ' + lasterr; break
            errs += 1
            if rng > 1 and errs < 60: rng = max(1, rng // 4); continue
            out['stoppedOnError'] = lasterr; break
        for l in logs:
            t0 = l['topics'][0]; d = bytes.fromhex(l['data'][2:])
            if t0 == TD:
                don.append({'block': int(l['blockNumber'], 16), 'blockHash': l['blockHash'], 'tx': l['transactionHash'], 'id': l['topics'][1], 'sender': l['topics'][2], 'amount0': int.from_bytes(d[:32], 'big'), 'amount1': int.from_bytes(d[32:64], 'big')})
            elif t0 == TS:
                nsw += 1; sq = int.from_bytes(d[64:96], 'big')
                if sq >> 128:
                    hi['n'] += 1; hi['pools'].add(l['topics'][1])
                    if len(hi['ex']) < 60: hi['ex'].append([int(l['blockNumber'], 16), l['transactionHash'], l['topics'][1], str(sq), str(int.from_bytes(d[96:128], 'big'))])
                if sq > mx: mx = sq; mxl = [int(l['blockNumber'], 16), l['transactionHash'], l['topics'][1]]
            elif t0 == TI:
                nin += 1; sq = int.from_bytes(d[96:128], 'big')
                if sq > mx: mx = sq; mxl = [int(l['blockNumber'], 16), l['transactionHash'], l['topics'][1]]
        e = b - 1
    out.update(lowestBlockRead=e + 1, complete=(e < lo), queries=q, errors=errs, lastError=lasterr, finalRange=rng, donateCount=len(don), donates=don[:40],
               firstDonate=min(don, key=lambda x: x['block']) if don else None)
    if wide: out.update(swapLogsWithPriceAtLeast2pow128=hi['n'], poolsWithSuchSwaps=len(hi['pools']), highPriceSwapExamples=hi['ex'], swapLogs=nsw, initializeLogs=nin, maxSqrtPriceX96=str(mx), maxSqrtPriceLog2=mx.bit_length(), maxSqrtPriceAt=mxl)
    out['after'] = rpc(url, 'web3_clientVersion', [], 30, 3)
except Exception as ex:
    out['fatal'] = str(ex)[:300]
json.dump(out, open(outp, 'w'), indent=1)
print(cid, net['name'], {k: out.get(k) for k in ('lo', 'head', 'lowestBlockRead', 'complete', 'queries', 'errors', 'finalRange', 'donateCount', 'swapLogsWithPriceAtLeast2pow128', 'swapLogs', 'initializeLogs', 'maxSqrtPriceLog2', 'fatal', 'stoppedOnError', 'deployBlockMethod')}, flush=True)
