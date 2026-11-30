"""Transactions of contracts that are known to call the PoolManager (direct callers in the traces, and every hook address of an
initialized pool) that carry a log of such a contract but no PoolManager log. eth_getLogs by address over the whole history."""
import sys, json, time, collections
sys.path.insert(0, 'scripts')
from rpc import *
callers = json.load(open('out/pm-callers.json'))['callers']
pools = json.load(open('out/value.json'))['pools']
addrs = set(callers) | {p['hooks'] for p in pools.values()}
addrs.discard('0x' + '0' * 40); addrs.discard(PM)
addrs = sorted(addrs)
pmtx = {l['transactionHash'] for l in json.load(open('raw/pmlogs-A.json'))}
found = collections.defaultdict(set); nlogs = 0; fails = []
def fetch(lo, hi, al):
    global nlogs
    try:
        r = call('A', 'eth_getLogs', [{'address': al, 'fromBlock': hex(lo), 'toBlock': hex(hi)}], 300)
    except Exception as e:
        if hi - lo < 2000 and len(al) == 1: fails.append((lo, hi, al[0], str(e)[:100])); return
        if hi - lo >= 2000:
            mid = (lo + hi) // 2; fetch(lo, mid, al); fetch(mid + 1, hi, al)
        else:
            h = len(al) // 2; fetch(lo, hi, al[:h]); fetch(lo, hi, al[h:])
        return
    nlogs += len(r)
    for l in r:
        if l['transactionHash'] not in pmtx: found[l['transactionHash']].add(l['address'])
lo = 45998000; t = time.time()
while lo <= PIN:
    hi = min(lo + 99999, PIN)
    for i in range(0, len(addrs), 60): fetch(lo, hi, addrs[i:i + 60])
    print(lo, nlogs, len(found), len(fails), round(time.time() - t), flush=True)
    lo = hi + 1
c = collections.Counter(a for s in found.values() for a in s)
json.dump({'addresses': len(addrs), 'logs': nlogs, 'txWithoutPmLog': {h: sorted(s) for h, s in found.items()}, 'byAddress': c.most_common(), 'fails': fails}, open('out/known-contracts.json', 'w'))
print('addresses', len(addrs), 'logs', nlogs, 'tx without PM log', len(found), 'fails', len(fails)); print(c.most_common(15))
