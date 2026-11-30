import json, time, sys
import pmgen, pmworld as p, pyevm_feed
from rpclib import rpc, build, head
URL = 'https://docs-demo.quiknode.pro'
def overrides(g):
    ov = {}
    for a, c in p.codes().items(): ov['0x%040x' % a] = {'code': '0x' + c.hex()}
    ov['0x%040x' % p.PM]['stateDiff'] = {'0x%064x' % 0: '0x%064x' % p.DRV, '0x%064x' % 2: '0x%064x' % p.DRV}
    for a, b in p.PRESET_BALANCE.items(): ov['0x%040x' % a]['balance'] = hex(b)
    ov['0x%040x' % p.HOOK_DELTA]['stateDiff'] = {'0x%064x' % s: '0x%064x' % v for s, v in g['hookSlots'].items()}
    for a in p.TOK.values(): ov['0x%040x' % a]['stateDiff'] = {'0x%064x' % p.PM: '0x%064x' % 10 ** 30}
    return ov
if __name__ == '__main__':
    print(build(URL), head(URL))
    g = pmgen.gen(1)
    data = p.script(g['items'] + g['probes'], False)
    tx = {'from': '0x%040x' % p.EOA, 'to': '0x%040x' % p.DRV, 'data': '0x' + data.hex()}
    t = time.time(); r = rpc(URL, 'eth_call', [tx, 'latest', overrides(g)]); print('eth_call', time.time() - t, str(r)[:200])
    t = time.time(); r = rpc(URL, 'debug_traceCall', [tx, 'latest', {'stateOverrides': overrides(g), 'disableStorage': True}], timeout=180, retries=1)
    s = json.dumps(r); print('struct trace', time.time() - t, len(s), 'steps', len(r['result']['structLogs']) if 'result' in r else r)
    if 'result' in r: print(r['result']['structLogs'][5], r['result'].keys())
    js = "{n:0, step:function(log,db){this.n++}, fault:function(log,db){}, result:function(ctx,db){return this.n}}"
    t = time.time(); r = rpc(URL, 'debug_traceCall', [tx, 'latest', {'stateOverrides': overrides(g), 'tracer': js}], timeout=180, retries=1); print('js tracer', time.time() - t, str(r)[:300])
