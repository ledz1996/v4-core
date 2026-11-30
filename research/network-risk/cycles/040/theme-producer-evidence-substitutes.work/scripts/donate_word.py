"""Check the fee growth words a mined Donate wrote. For up to <n> Donate logs of a network whose block holds no other log of the
same pool, read feeGrowthGlobal0X128, feeGrowthGlobal1X128 and liquidity of the pool (slots keccak(id . 6) + 1, 2, 3) at block-1
and at the block, and compare the difference with floor(amount * 2^128 / liquidity) (src/libraries/Pool.sol:473-478).
Then try anchor.py (Merkle proof of the two words against the state root of the block header, header compared with a second
provider when one is given). Read-only. Usage: donate_word.py <chainId> <n> [second url]"""
import sys, os, json, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
from rpc import rpc
from evm import keccak
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cid, n = int(sys.argv[1]), int(sys.argv[2]); second = sys.argv[3] if len(sys.argv) > 3 else None
cands = [json.load(open(os.path.join(W, 'out', f))) for f in os.listdir(os.path.join(W, 'out')) if f.startswith('donate-%d' % cid) and f.endswith('.json') and not f.startswith('donate-word')]
j = max(cands, key=lambda x: x.get('donateCount') or 0)
url, pm = j['url'], j['pm']; M = (1 << 256) - 1
out = {'chainId': cid, 'url': url, 'pm': pm, 'before': rpc(url, 'web3_clientVersion', []), 'checks': []}
seen = set()
for d in j['donates']:
    if len(out['checks']) >= n: break
    if d['block'] in seen: continue
    seen.add(d['block'])
    try:
        logs = rpc(url, 'eth_getLogs', [{'address': pm, 'fromBlock': hex(d['block']), 'toBlock': hex(d['block'])}])
        same = [l for l in logs if len(l['topics']) > 1 and l['topics'][1] == d['id']]
        TD, TS = j['donateTopic'], '0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
        if any(l['topics'][0] not in (TD, TS) for l in same): continue
        base = int.from_bytes(keccak(bytes.fromhex(d['id'][2:]) + (6).to_bytes(32, 'big')), 'big')
        rd = lambda k, b: int(rpc(url, 'eth_getStorageAt', [pm, hex((base + k) & M), hex(b)]), 16)
        b = d['block']
        f0a, f1a, La = rd(1, b - 1), rd(2, b - 1), rd(3, b - 1)
        f0b, f1b, Lb = rd(1, b), rd(2, b), rd(3, b)
        s128 = lambda h: (int(h, 16) - (1 << 256)) if int(h, 16) >> 255 else int(h, 16)
        don0 = don1 = 0; in0 = in1 = False; Lok = La == Lb and La > 0
        for l in same:
            dt = l['data'][2:]
            if l['topics'][0] == TD: don0 += (int(dt[:64], 16) << 128) // La if La else 0; don1 += (int(dt[64:128], 16) << 128) // La if La else 0
            else:
                if s128(dt[:64]) < 0: in0 = True
                if s128(dt[64:128]) < 0: in1 = True
                if int(dt[192:256], 16) != La: Lok = False
        if not Lok: continue
        # a currency is checked when it was donated and no swap of the pool in this block took it as input (fees accrue on the input side)
        chk0 = don0 > 0 and not in0; chk1 = don1 > 0 and not in1
        if not (chk0 or chk1): continue
        rec = {'block': b, 'blockHash': d['blockHash'], 'tx': d['tx'], 'pool': d['id'], 'poolLogsInBlock': len(same), 'liquidity': str(La),
               'feeGrowth0Delta': str((f0b - f0a) & M), 'feeGrowth1Delta': str((f1b - f1a) & M), 'expectedFromDonates0': str(don0) if chk0 else 'not checked (swap input side)',
               'expectedFromDonates1': str(don1) if chk1 else 'not checked (swap input side)',
               'equal': (not chk0 or ((f0b - f0a) & M) == don0) and (not chk1 or ((f1b - f1a) & M) == don1)}
        try:
            cmd = ['python3', '/home/user/v4-core/research/network-risk/tools/opdiff/anchor.py', 'verify', url, pm, str(b), hex((base + 1) & M), hex((base + 2) & M), hex((base + 3) & M)] + (['--second', second] if second else [])
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            rec['anchorExit'] = p.returncode; rec['anchor'] = (p.stdout or p.stderr)[-1500:]
        except Exception as e:
            rec['anchor'] = 'exc ' + str(e)[:200]
        out['checks'].append(rec)
        print(cid, b, 'equal', rec['equal'], rec['feeGrowth0Delta'], rec['expectedFromDonates0'], rec['feeGrowth1Delta'], rec['expectedFromDonates1'], 'anchor exit', rec.get('anchorExit'), flush=True)
    except Exception as e:
        out.setdefault('errors', []).append([d['block'], str(e)[:200]])
        if len(out['errors']) > 6: break
out['after'] = rpc(url, 'web3_clientVersion', [])
json.dump(out, open(os.path.join(W, 'out', 'donate-word-%d.json' % cid), 'w'), indent=1)
print(cid, 'checked', len(out['checks']), 'equal', sum(1 for c in out['checks'] if c['equal']), 'errors', out.get('errors', [])[:2])
