"""eth_getStorageAt for every slot the traces touched, at the pinned block, on the official endpoint and both replicas.
Compares the three with each other and with the final value of the taint replay's version chain."""
import sys, json, hashlib, time
sys.path.insert(0, 'scripts')
from rpc import *
V = json.load(open('out/taint-versions.json'))['versions']
final = {}
for v in V:
    if v['live']: final[v['slot']] = v['value']
slots = sorted(final, key=lambda s: int(s, 16))
extra = ['0x0', '0x1', '0x2', '0x3', '0x4', '0x5', '0x6', '0x7', '0x8']
slots = slots + [s for s in extra if s not in final]
res = {}
from keccak import keccak256
SEL = keccak256(b'extsload(bytes32[])')[:4].hex()
def extsload(ep, chunk):
    data = '0x' + SEL + format(32, '064x') + format(len(chunk), '064x') + ''.join(format(int(s, 16), '064x') for s in chunk)
    r = call(ep, 'eth_call', [{'to': PM, 'data': data}, hex(PIN)], 180)
    b = bytes.fromhex(r[2:]); n = int.from_bytes(b[32:64], 'big'); assert n == len(chunk)
    return [hex(int.from_bytes(b[64 + 32 * i: 96 + 32 * i], 'big')) for i in range(n)]
import random
random.seed(40)
sample = random.sample(slots, 400)
for ep in ('O', 'A', 'B'):
    vals = {}
    for i in range(0, len(slots), 400):
        chunk = slots[i:i + 400]
        for s, x in zip(chunk, extsload(ep, chunk)): vals[s] = x
    res[ep] = vals
    json.dump(vals, open(f'raw/storage-{ep}-{PIN}.json', 'w'))
    # direct state reads for a sample, to show that the extsload path returns the state words
    bad = 0
    for i in range(0, len(sample), 20):
        chunk = sample[i:i + 20]
        r = batch(ep, [('eth_getStorageAt', [PM, '0x' + format(int(s, 16), '064x'), hex(PIN)]) for s in chunk])
        for s, x in zip(chunk, r): bad += hex(int(x['result'], 16)) != vals[s]
    print(ep, 'slots', len(vals), 'direct sample mismatches', bad, 'of', len(sample), flush=True)
    res[ep + '_directBad'] = bad
hdr = {ep: call(ep, 'eth_getBlockByNumber', [hex(PIN), False]) for ep in ('O', 'A', 'B')}
d_oa = [s for s in slots if res['O'][s] != res['A'][s]]; d_ob = [s for s in slots if res['O'][s] != res['B'][s]]
d_fin = [s for s in final if res['O'][s] != final[s]]
out = {'pin': PIN, 'pinHash': {ep: hdr[ep]['hash'] for ep in hdr}, 'slots': len(slots), 'nonzero': sum(1 for s in slots if int(res['O'][s], 16)),
       'official_vs_A': len(d_oa), 'official_vs_B': len(d_ob), 'official_vs_replayChain': len(d_fin), 'examples': (d_oa + d_ob + d_fin)[:10],
       'extraSlots': {s: res['O'][s] for s in extra}, 'directSampleMismatches': {ep: res[ep + '_directBad'] for ep in ('O', 'A', 'B')}, 'directSample': 400}
json.dump(out, open('out/storage_cmp.json', 'w'), indent=1); print(json.dumps(out, indent=1))
