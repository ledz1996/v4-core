"""Plant one fault in the receipts of seeded blocks and check that the recomputed receipts root no longer equals the header."""
import sys, json, gzip, os, random
sys.path.insert(0, 'scripts')
import roots
blocks = sorted(int(f.split('.')[0]) for f in os.listdir('raw/blocks-O'))
random.seed(40); res = []
for what in ('data', 'status', 'gas', 'topic', 'drop', 'address', 'reorder'):
    for b in random.sample(blocks, 8):
        d = json.load(gzip.open(f'raw/blocks-O/{b}.json.gz', 'rt')); rc = d['receipts']; blk = d['block']
        cands = [r for r in rc if int(r['cumulativeGasUsed'], 16) != 0 and r['logs']]
        if not cands: continue
        tgt = cands[0]; l = tgt['logs'][0]
        if what == 'data': l['data'] = (l['data'][:-1] + ('0' if l['data'][-1] != '0' else '1')) if len(l['data']) > 2 else '0x01'
        elif what == 'status': tgt['status'] = '0x0' if tgt['status'] == '0x1' else '0x1'
        elif what == 'gas': tgt['cumulativeGasUsed'] = hex(int(tgt['cumulativeGasUsed'], 16) + 1)
        elif what == 'topic': l['topics'][0] = l['topics'][0][:-1] + ('0' if l['topics'][0][-1] != '0' else '1')
        elif what == 'drop': tgt['logs'].pop()
        elif what == 'address': l['address'] = l['address'][:-1] + ('0' if l['address'][-1] != '0' else '1')
        elif what == 'reorder':
            if len(tgt['logs']) < 2 or tgt['logs'][0] == tgt['logs'][1]: continue
            tgt['logs'][0], tgt['logs'][1] = tgt['logs'][1], tgt['logs'][0]
        root, rs = roots.receipts_root(rc)
        res.append({'block': b, 'fault': what, 'caught': '0x' + root.hex() != blk['receiptsRoot']})
print(sum(r['caught'] for r in res), 'of', len(res))
json.dump(res, open('out/selftest-roots.json', 'w'), indent=0)
