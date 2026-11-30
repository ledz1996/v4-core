"""For every network where a Donate log was found, ask a second public provider for the receipt of one Donate transaction and
compare block hash, log address, topic and data. Records both providers' client versions. Read-only.
Usage: donate_confirm.py <out.json>"""
import sys, os, json, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECOND = {1: ['https://eth.drpc.org', 'https://eth.llamarpc.com', 'https://rpc.flashbots.net'], 10: ['https://optimism-rpc.publicnode.com', 'https://optimism.drpc.org'],
          8453: ['https://base-rpc.publicnode.com', 'https://mainnet.base.org/'], 130: ['https://unichain-rpc.publicnode.com', 'https://unichain.drpc.org'],
          7777777: ['https://zora.drpc.org'], 480: ['https://worldchain.drpc.org', 'https://worldchain-mainnet.gateway.tenderly.co'], 57073: ['https://rpc-qnd.inkonchain.com', 'https://ink.drpc.org'],
          1868: ['https://soneium.drpc.org', 'https://soneium-rpc.publicnode.com'], 42220: ['https://celo-rpc.publicnode.com', 'https://celo.drpc.org'], 196: ['https://xlayerrpc.okx.com', 'https://xlayer.drpc.org'],
          42161: ['https://arbitrum-one-rpc.publicnode.com', 'https://arbitrum.drpc.org'], 4663: [], 99901: [], 137: ['https://polygon.drpc.org', 'https://polygon-rpc.com', 'https://polygon-bor-rpc.publicnode.com'],
          56: ['https://bsc-dataseed1.bnbchain.org', 'https://bsc.drpc.org'], 43114: ['https://api.avax.network/ext/bc/C/rpc'], 143: ['https://rpc.monad.xyz', 'https://rpc2.monad.xyz'],
          4326: ['https://rpc-megaeth-mainnet.globalstake.io'], 4217: [], 5042: [], 999: ['https://rpc.purroofgroup.com']}
best = {}
for f in sorted(glob.glob(os.path.join(W, 'out', 'donate-*.json'))):
    j = json.load(open(f))
    if not isinstance(j, dict) or 'donates' not in j: continue
    if j.get('donateCount') and (j['chainId'] not in best or j['donateCount'] > best[j['chainId']]['donateCount']): best[j['chainId']] = j
out = []
for cid, j in sorted(best.items()):
    d = j['donates'][0]
    rec = {'chainId': cid, 'name': j['name'], 'first': {'url': j['url'], 'client': j.get('before')}, 'donate': d, 'second': None}
    for u in SECOND.get(cid, []):
        if u.rstrip('/') == j['url'].rstrip('/'): continue
        try:
            v = rpc(u, 'web3_clientVersion', [], 25, 1)
            r = rpc(u, 'eth_getTransactionReceipt', [d['tx']], 25, 1)
            lg = [l for l in r['logs'] if l['address'].lower() == j['pm'].lower() and l['topics'][0] == j['donateTopic']]
            ok = r['blockHash'] == d['blockHash'] and len(lg) >= 1 and any(l['topics'][1] == d['id'] and int(l['data'][2:66], 16) == d['amount0'] and int(l['data'][66:130], 16) == d['amount1'] for l in lg)
            rec['second'] = {'url': u, 'client': v, 'sameBlockHashAndLog': ok, 'status': r.get('status')}
            break
        except Exception as e:
            rec.setdefault('refused', []).append([u, str(e)[:120]])
    out.append(rec)
    print(cid, j['name'], j['donateCount'], d['block'], rec['first']['client'], '|', rec['second'], rec.get('refused'), flush=True)
json.dump(out, open(sys.argv[1], 'w'), indent=1)
