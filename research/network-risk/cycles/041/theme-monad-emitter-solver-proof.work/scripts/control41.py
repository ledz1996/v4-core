"""Cycle 41, control. Two mined exact-output oneForZero swaps on Monad (block numbers from the cycle 40 index, everything
else fetched here): the amountIn of src/libraries/SwapMath.sol:100-102 is getAmount1Delta(current, next, liquidity, true).
The emitted streams of blocks 0x59e2 > 0x5810 > 0x585b > 0x5881 > 0x5a34 are evaluated as z3 terms (helpers as
mathematics) on the liquidity and the two prices read from chain, and amountIn + ceil(amountIn*fee/(1e6-fee)) must equal
the amount1 of the Swap log in the block's receipts.
usage: python3 -I control41.py <dump.json> <out.json> <rawdir>"""
import sys, os, json, time, urllib.request, hashlib, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.setrecursionlimit(100000)
import z3, ufs as UF, x86z3 as X, prove41 as P41, chain41 as C, zcompile as ZC
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
from evm import keccak
D = json.load(open(sys.argv[1])); outf = sys.argv[2]; RAW = sys.argv[3]; os.makedirs(RAW, exist_ok=True)
EP = {'official': 'https://rpc.monad.xyz', 'monadinfra': 'https://rpc-mainnet.monadinfra.com'}
PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'
LOG = open(os.path.join(RAW, 'control-rpc.jsonl'), 'a'); _id = [0]
def rpc(ep, m, p, timeout=60):
    _id[0] += 1
    body = json.dumps({'jsonrpc': '2.0', 'id': _id[0], 'method': m, 'params': p}).encode()
    req = urllib.request.Request(EP[ep], body, {'content-type': 'application/json', 'user-agent': 'rpc-client/1.0'})
    for k in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r: d = json.loads(r.read())
            break
        except Exception as e:
            d = {'error': repr(e)[:200]}; time.sleep(2 * (k + 1))
    LOG.write(json.dumps({'t': round(time.time(), 1), 'ep': ep, 'm': m, 'p': p if len(str(p)) < 300 else str(p)[:300], 'r': d.get('result') if len(str(d.get('result'))) < 4000 else 'sha256:' + hashlib.sha256(json.dumps(d.get('result'), sort_keys=True).encode()).hexdigest(), 'err': d.get('error')}) + '\n'); LOG.flush()
    if 'error' in d: raise RuntimeError(str(d['error'])[:300])
    return d['result']
M = (1 << 256) - 1
def w(x): return (x & M).to_bytes(32, 'big')
def i128(b): v = int.from_bytes(b, 'big'); return v - (1 << 128) if v >> 127 else v
TSWAP = '0x' + keccak(b'Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)').hex()

# the chain as one evaluable function: entry words -> (blocks taken, exit, result word)
u = UF.UFs('concrete'); S = P41.Setup(D['0x59e2'], 'c')
paths, storage0, _ = C.x86_chain(D, 0x59e2, {0x330}, S, u)
comp = []
for s, seq, ex, nxt in paths:
    terms = list(s.path)
    if ex[0] == 'table': terms += [s.word_at(32 * ((s.rbp_off // 32) - 1)), ex[1]]
    f, names = ZC.compile_terms(terms); comp.append((f, names, len(s.path), seq, ex))
def chain(words):
    hit = []
    for f, names, nc, seq, ex in comp:
        env = {}
        for nm in names:
            if nm.startswith('c_sm'): env[nm] = words.get(-int(nm[4:]), 0)
            elif nm.startswith('c_s') and nm[3:].isdigit(): env[nm] = words.get(int(nm[3:]), 0)
            else: raise KeyError(nm)
        v = f(env)
        if all(v[:nc]): hit.append(([hex(b) for b in seq], ex[0], v[nc] if ex[0] == 'table' else None, v[nc + 1] if ex[0] == 'table' else None))
    assert len(hit) == 1, hit
    return hit[0]

out = {'clientVersion': {}, 'swaps': []}
for ep in EP: out['clientVersion'][ep] = [rpc(ep, 'web3_clientVersion', [])]
TXS = ['0x0aa8afe8e053ede17903c4044b40b7366f8155afa82b3a38360b8d9f9191e797', '0xb056e39f5a92aec7ae']
for txp in TXS:
    rec = {'txPrefix': txp}
    if len(txp) < 66:
        # only a prefix is on the cycle 40 index line; find the full hash in the block
        blk = rpc('official', 'eth_getBlockByNumber', [hex(126626514), False]); tx = [t for t in blk['transactions'] if t.startswith(txp)][0]
    else: tx = txp
    rec['tx'] = tx
    rc = rpc('official', 'eth_getTransactionReceipt', [tx]); rc2 = rpc('monadinfra', 'eth_getTransactionReceipt', [tx])
    bn = int(rc['blockNumber'], 16); rec['block'] = bn; rec['blockHash'] = rc['blockHash']; rec['status'] = rc['status']
    rec['receiptEqualOnTwoEndpoints'] = rc['logs'] == rc2['logs'] and rc['blockHash'] == rc2['blockHash'] and rc['status'] == rc2['status']
    h1 = rpc('official', 'eth_getBlockByNumber', [hex(bn), False]); h2 = rpc('monadinfra', 'eth_getBlockByNumber', [hex(bn), False])
    rec['header'] = {'hash': h1['hash'], 'receiptsRoot': h1['receiptsRoot'], 'stateRoot': h1['stateRoot'], 'equalOnTwoEndpoints': h1['hash'] == h2['hash'] and h1['receiptsRoot'] == h2['receiptsRoot'], 'hashMatchesReceipt': h1['hash'] == rc['blockHash']}
    fin = rpc('official', 'eth_getBlockByNumber', ['finalized', False]); rec['finalizedBlock'] = int(fin['number'], 16); rec['belowFinalized'] = bn <= rec['finalizedBlock']
    evs = [l for l in rc['logs'] if l['address'].lower() == PM and l['topics'][0] == TSWAP]
    rec['swapLogs'] = len(evs); rec['results'] = []
    pre = rpc('official', 'debug_traceTransaction', [tx, {'tracer': 'prestateTracer'}]).get(PM, {}).get('storage', {})
    pre = {int(k, 16): int(v, 16) for k, v in pre.items()}
    seen = set()
    for l in evs:
        pid = bytes.fromhex(l['topics'][1][2:]); d = bytes.fromhex(l['data'][2:])
        ev = {'amount0': i128(d[16:32]), 'amount1': i128(d[48:64]), 'sqrtPriceX96': int.from_bytes(d[64:96], 'big'), 'liquidity': int.from_bytes(d[96:128], 'big'), 'fee': int.from_bytes(d[160:192], 'big')}
        r = {'pool': l['topics'][1], 'event': {k: str(v) for k, v in ev.items()}}
        base = int.from_bytes(keccak(pid + w(6)), 'big')
        if pid in seen or base not in pre: r['skipped'] = 'second swap of the pool in the transaction or slot0 not in the prestate'; rec['results'].append(r); continue
        seen.add(pid)
        if not (ev['amount1'] < 0 and ev['amount0'] > 0): r['skipped'] = 'not oneForZero'; rec['results'].append(r); continue
        p0 = pre[base] & ((1 << 160) - 1); L0 = pre.get(base + 3, 0) & ((1 << 128) - 1); proto = (pre[base] >> 184) & 0xffffff
        r['before'] = {'sqrtPriceX96': str(p0), 'liquidity': str(L0), 'protocolFee': proto, 'slot0Slot': hex(base)}
        # same slot at the parent block from the second endpoint (differs only if an earlier transaction of the block touched the pool)
        try: r['slot0AtParentBlockSecondEndpoint'] = rpc('monadinfra', 'eth_getStorageAt', [PM, hex(base), hex(bn - 1)])
        except Exception as e: r['slot0AtParentBlockSecondEndpoint'] = 'error ' + str(e)[:80]
        if L0 != ev['liquidity']: r['skipped'] = 'liquidity changed inside the swap (a tick was crossed)'; rec['results'].append(r); continue
        seq, how, amt_in, dest = chain({-1: p0, -2: ev['sqrtPriceX96'], -3: L0, -4: 0x1234})
        fee = ev['fee']; feeamt = -(-(amt_in * fee) // (1000000 - fee))
        r['streams'] = {'blocks': seq, 'exit': how, 'amountIn': str(amt_in), 'returnsTo': hex(dest)}
        r['plainInteger'] = str(-(-(L0 * abs(p0 - ev['sqrtPriceX96'])) // (1 << 96)))
        r['amountInPlusFee'] = str(amt_in + feeamt); r['eventAmount1Negated'] = str(-ev['amount1'])
        r['equal'] = amt_in + feeamt == -ev['amount1'] and proto == 0
        rec['results'].append(r)
    out['swaps'].append(rec)
    print(tx[:18], bn, [(x.get('equal'), x.get('skipped'), x.get('streams', {}).get('blocks')) for x in rec['results']], rec['receiptEqualOnTwoEndpoints'], rec['header']['equalOnTwoEndpoints'], rec['belowFinalized'], flush=True)
for ep in EP: out['clientVersion'][ep].append(rpc(ep, 'web3_clientVersion', []))
# outside check of the review's keccak on one value
try: out['castKeccakCheck'] = subprocess.run(['cast', 'keccak', 'Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)'], capture_output=True, text=True, timeout=30).stdout.strip() == TSWAP
except Exception as e: out['castKeccakCheck'] = str(e)[:80]
json.dump(out, open(outf, 'w'), indent=1); print(out['clientVersion'], out['castKeccakCheck'])
