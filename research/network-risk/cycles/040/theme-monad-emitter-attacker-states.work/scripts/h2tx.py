import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc40 import R, EP, PM, W
h = sys.argv[1]
out = {}
for n in ('official', 'monadinfra'):
    rc = R(EP[n], 'eth_getTransactionReceipt', [h])
    out[n] = {'status': rc['status'], 'block': int(rc['blockNumber'], 16), 'blockHash': rc['blockHash'], 'gasUsed': rc['gasUsed'], 'to': rc['to'], 'from': rc['from'],
              'logs': [{'address': l['address'], 'topics': l['topics'], 'data': l['data']} for l in rc['logs'] if l['address'].lower() == PM]}
ct = R(EP['official'], 'debug_traceTransaction', [h, {'tracer': 'callTracer', 'tracerConfig': {'withLog': True}}])
def walk(n, d=0, acc=None):
    if (n.get('to') or '').lower() == PM: acc.append({'depth': d, 'type': n['type'], 'from': n['from'], 'input': n.get('input', ''), 'output': n.get('output', ''), 'error': n.get('error'), 'value': n.get('value')})
    for c in n.get('calls', []): walk(c, d + 1, acc)
    return acc
out['pmFrames'] = walk(ct, 0, [])
out['receiptsAgree'] = out['official'] == out['monadinfra']
json.dump(out, open(os.path.join(W, 'raw', 'tx-%s.json' % h[:12]), 'w'), indent=1)
print('agree', out['receiptsAgree'], out['official']['status'], out['official']['block'], out['official']['blockHash'])
for l in out['official']['logs']: print(l['topics'][0][:12], l['topics'][1:], l['data'][:400])
for f in out['pmFrames']: print(f['depth'], f['type'], f['input'][:10], len(f['input']), f['error'], f['output'][:140])
