import json, sys, hashlib
sys.path.insert(0, 'scripts')
from rpc import *
START = 45998000
for ep in ('A', 'B'):
    out = []
    lo = START
    while lo <= PIN:
        hi = min(lo + 99999, PIN)
        r = call(ep, 'eth_getLogs', [{'address': PM, 'fromBlock': hex(lo), 'toBlock': hex(hi)}], 300)
        out += r; print(ep, lo, hi, len(r), flush=True)
        lo = hi + 1
    json.dump(out, open(f'raw/pmlogs-{ep}.json', 'w'))
    print(ep, len(out), hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest())
