import sys, json
sys.path.insert(0, 'scripts')
from rpc import *
tx = sys.argv[1]; ep = sys.argv[2] if len(sys.argv) > 2 else 'A'
t = call(ep, 'eth_getTransactionByHash', [tx]); r = call(ep, 'eth_getTransactionReceipt', [tx])
bn = int(t['blockNumber'], 16); ti = int(t['transactionIndex'], 16)
c = {'from': t['from'], 'to': t['to'], 'gas': t['gas'], 'value': t['value'], 'data': t['input']}
if t.get('maxFeePerGas'): c['maxFeePerGas'] = t['maxFeePerGas']; c['maxPriorityFeePerGas'] = t['maxPriorityFeePerGas']
else: c['gasPrice'] = t['gasPrice']
opts = {'tracer': 'callTracer', 'tracerConfig': {'withLog': True}}
if len(sys.argv) > 4: opts['stateOverrides'] = {PM: {'stateDiff': {sys.argv[3]: sys.argv[4]}}}
res = call(ep, 'debug_traceCallMany', [[{'transactions': [c]}], {'blockNumber': hex(bn), 'transactionIndex': ti}, opts], 120)
def logs(fr, out):
    if fr.get('error'): return out
    items = [(l.get('position', 0), 'L', l) for l in fr.get('logs', [])] 
    for l in fr.get('logs', []): out.append((l['address'], tuple(l['topics']), l['data']))
    for ch in fr.get('calls', []): logs(ch, out)
    return out
fr = res[0][0]
got = sorted(logs(fr, []))
want = sorted((l['address'], tuple(l['topics']), l['data']) for l in r['logs'])
print('block', bn, 'index', ti, 'gasUsed sim', fr.get('gasUsed'), 'mined', r['gasUsed'], 'error', fr.get('error'), 'logs sim', len(got), 'mined', len(want), 'equal', got == want)
