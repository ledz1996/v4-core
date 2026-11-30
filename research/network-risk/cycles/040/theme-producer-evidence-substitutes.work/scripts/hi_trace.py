"""Trace the swaps a log scan found at prices of 2^128 or more for PoolManager pc hits (site B at 22639 and the other never-run pcs).
Read-only debug_traceTransaction with a JavaScript tracer. Usage: hi_trace.py <chainId> <donate json> <url> <out.json>"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
cid, src, url, outp = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
j = json.load(open(src)); PM = j['pm'].lower()
TR = """{
  h: {}, pend: null, d: [],
  step: function (log, db) {
    var dp = log.getDepth();
    while (this.d.length > dp) this.d.pop();
    if (this.d.length < dp) { var a = (dp > 1 && this.pend) ? this.pend : toHex(log.contract.getAddress()); this.pend = null; while (this.d.length < dp) this.d.push(a); }
    if (this.d[dp - 1] != '%s') return;
    var pc = log.getPC();
    if (pc == 19586) { var k = log.stack.peek(0) >= (1n << 255n) ? 'exactInStep' : 'exactOutStep'; this.h[k] = (this.h[k] || 0) + 1; return; }
    if (pc == 10491 || pc == 10513 || pc == 21017 || pc == 22378 || pc == 22513 || pc == 22639 || pc == 22721 || pc == 22763 || pc == 20958 || pc == 23924 || pc == 22585 || pc == 22892)
      this.h[pc] = (this.h[pc] || 0) + 1;
  },
  enter: function (f) { this.pend = toHex(f.getTo()); }, exit: function (r) {},
  fault: function (log, db) {}, result: function (ctx, db) { return this.h; }
}""" % PM
out = {'chainId': cid, 'url': url, 'before': rpc(url, 'web3_clientVersion', []), 'swapsAtHighPrice': j.get('swapLogsWithPriceAtLeast2pow128'), 'scanComplete': j.get('complete'), 'traces': []}
seen = set()
for b, tx, pool, sq, liq in j.get('highPriceSwapExamples', []):
    if tx in seen: continue
    seen.add(tx)
    try: r = rpc(url, 'debug_traceTransaction', [tx, {'tracer': TR, 'timeout': '60s'}], 90, 1)
    except Exception as e: r = 'ERR ' + str(e)[:200]
    out['traces'].append({'block': b, 'tx': tx, 'pool': pool, 'sqrtPriceX96': sq, 'liquidity': liq, 'pmHits': r})
    print(cid, b, tx[:12], sq, liq, r)
out['after'] = rpc(url, 'web3_clientVersion', [])
json.dump(out, open(outp, 'w'), indent=1)
