"""HyperEVM PoolManager blocks after the cycle 37 census: which of the never-run pcs executed inside the PoolManager.
Blocks with a PoolManager log from <from> to head are traced on a replica with a tracer that counts, in PoolManager frames only,
executions at the listed pcs and the sign of amountRemaining at pc 19586 (SLT; non-negative means an exact-output step).
Read-only. Usage: pm_pcs.py <from block> <out.json>"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import rpc
URL = 'https://rpc.hyperlend.finance/archive'; PM = '0x12d4fd9c5dedd00ab8a0bce2cf0167bbf94b6b1f'
frm, outp = int(sys.argv[1]), sys.argv[2]
TR = """{
  h: {}, pend: null, d: [],
  step: function (log, db) {
    var dp = log.getDepth();
    while (this.d.length > dp) this.d.pop();
    if (this.d.length < dp) { var a = (dp > 1 && this.pend) ? this.pend : toHex(log.contract.getAddress()); this.pend = null; while (this.d.length < dp) this.d.push(a); }
    if (this.d[dp - 1] != '%s') return;
    var pc = log.getPC();
    if (pc == 19586) { var k = log.stack.peek(0) >= (1n << 255n) ? 'exactInStep' : 'exactOutStep'; this.h[k] = (this.h[k] || 0) + 1; return; }
    if (pc == 10491 || pc == 10513 || pc == 21017 || pc == 22378 || pc == 22513 || pc == 22639 || pc == 22721 || pc == 22763 || pc == 20958 || pc == 23924 || pc == 20802 || pc == 20840 || pc == 22892 || pc == 20231)
      this.h[pc] = (this.h[pc] || 0) + 1;
  },
  enter: function (f) { this.pend = toHex(f.getTo()); }, exit: function (r) {},
  fault: function (log, db) {}, result: function (ctx, db) { return this.h; }
}""" % PM
v0 = rpc(URL, 'web3_clientVersion', []); head = int(rpc(URL, 'eth_blockNumber', []), 16)
logs = []; b = frm
while b <= head:
    e = min(head, b + 49999); logs += rpc(URL, 'eth_getLogs', [{'address': PM, 'fromBlock': hex(b), 'toBlock': hex(e)}], 120); b = e + 1
blocks = sorted({int(l['blockNumber'], 16) for l in logs})
tot = {}; per = {}
for bn in blocks:
    r = rpc(URL, 'debug_traceBlockByNumber', [hex(bn), {'tracer': TR, 'timeout': '120s'}], 200)
    hb = rpc(URL, 'eth_getBlockByNumber', [hex(bn), False])
    agg = {}
    for t in r:
        for k, v in (t.get('result') or {}).items(): agg[k] = agg.get(k, 0) + v; tot[k] = tot.get(k, 0) + v
    per[bn] = {'hash': hb['hash'], 'receiptsRoot': hb['receiptsRoot'], 'hits': agg}
by = {}
for l in logs: by[l['topics'][0]] = by.get(l['topics'][0], 0) + 1
out = {'url': URL, 'before': v0, 'after': rpc(URL, 'web3_clientVersion', []), 'from': frm, 'head': head, 'pmLogs': len(logs), 'byTopic0': by, 'blocks': blocks, 'totals': tot, 'perBlock': per}
json.dump(out, open(outp, 'w'), indent=1); print({k: v for k, v in out.items() if k != 'perBlock'})
