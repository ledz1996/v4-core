"""Arc: fee growth words written by a block that holds a Donate and one swap of the same pool with the donated currency as input.
Expected feeGrowthGlobal1 delta = floor(donate * 2^128 / L) + floor(swapFee * 2^128 / L), with the swap fee of a single step
taken two ways: exact input (fee = total - floor(total * (1e6 - f) / 1e6), SwapMath.sol:64-82) and exact output
(fee = ceil(amountIn * f / (1e6 - f)) with amountIn + fee = total, SwapMath.sol:103). Read-only. Usage: donate_word_arc.py"""
import sys, os, json, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
from rpc import rpc
from evm import keccak
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
j = json.load(open(os.path.join(W, 'out', 'donate-5042.json'))); url, pm = j['url'], j['pm']; M = (1 << 256) - 1
TS = '0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'; TD = j['donateTopic']
s = lambda h: (int(h, 16) - (1 << 256)) if int(h, 16) >> 255 else int(h, 16)
out = {'chainId': 5042, 'url': url, 'before': rpc(url, 'web3_clientVersion', []), 'checks': []}
for b in sorted({d['block'] for d in j['donates']}, reverse=True):
    d = [x for x in j['donates'] if x['block'] == b][0]
    logs = rpc(url, 'eth_getLogs', [{'address': pm, 'fromBlock': hex(b), 'toBlock': hex(b)}])
    same = [l for l in logs if len(l['topics']) > 1 and l['topics'][1] == d['id']]
    base = int.from_bytes(keccak(bytes.fromhex(d['id'][2:]) + (6).to_bytes(32, 'big')), 'big')
    rd = lambda k, bb: int(rpc(url, 'eth_getStorageAt', [pm, hex((base + k) & M), hex(bb)]), 16)
    try: f1a, La, f1b, Lb, f0a, f0b = rd(2, b - 1), rd(3, b - 1), rd(2, b), rd(3, b), rd(1, b - 1), rd(1, b)
    except Exception as e: out['checks'].append({'block': b, 'err': str(e)[:200]}); continue
    if La != Lb or La == 0: continue
    don1 = 0; sw_in = []; sw0 = []; ok = True
    for l in same:
        dt = l['data'][2:]
        if l['topics'][0] == TD: don1 += (int(dt[64:128], 16) << 128) // La; ok = ok and int(dt[:64], 16) == 0
        elif l['topics'][0] == TS:
            a0, a1, liq, fee = s(dt[:64]), s(dt[64:128]), int(dt[192:256], 16), int(dt[320:384], 16)
            if liq != La: ok = False
            if a1 < 0: sw_in.append((-a1, fee))
            if a0 < 0: sw0.append((-a0, fee))
    if not ok: continue
    def fee_exact_in(t, f): return t - (t * (10 ** 6 - f)) // 10 ** 6
    def fee_exact_out(t, f):
        # largest amountIn x with x + ceil(x f / (1e6 - f)) == t
        x = (t * (10 ** 6 - f)) // 10 ** 6
        for y in range(max(0, x - 3), x + 4):
            if y + -(-y * f // (10 ** 6 - f)) == t: return t - y
        return None
    import itertools
    got1 = (f1b - f1a) & M; got0 = (f0b - f0a) & M
    def match(swaps, got, don):
        opts = [[fee_exact_in(t, f), fee_exact_out(t, f)] for t, f in swaps]
        for combo in itertools.product(*opts) if opts else [()]:
            if None in combo: continue
            if don + sum((c << 128) // La for c in combo) == got: return ['exactIn' if c == o[0] else 'exactOut' for c, o in zip(combo, opts)]
        return None
    m1 = match(sw_in, got1, don1); m0 = match(sw0, got0, 0)
    rec = {'block': b, 'blockHash': d['blockHash'], 'pool': d['id'], 'liquidity': str(La), 'donateShare1': str(don1), 'swapsWithCurrency1Input': sw_in, 'swapsWithCurrency0Input': sw0,
           'feeGrowth1Delta': str(got1), 'feeGrowth0Delta': str(got0), 'currency1Explained': m1, 'currency0Explained': m0, 'equal': m1 is not None and m0 is not None}
    try:
        p = subprocess.run(['python3', '/home/user/v4-core/research/network-risk/tools/opdiff/anchor.py', 'verify', url, pm, str(b), hex((base + 1) & M), hex((base + 2) & M), hex((base + 3) & M)], capture_output=True, text=True, timeout=120)
        rec['anchorExit'] = p.returncode; rec['anchor'] = (p.stdout or p.stderr)[-1200:]
    except Exception as e: rec['anchor'] = 'exc ' + str(e)[:200]
    out['checks'].append(rec); print(b, rec['equal'], m1, m0, got1, don1, 'anchor', rec.get('anchorExit'), flush=True)
out['after'] = rpc(url, 'web3_clientVersion', [])
json.dump(out, open(os.path.join(W, 'out', 'donate-word-5042.json'), 'w'), indent=1)
