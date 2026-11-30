import json, sys, collections, re, os
pfx = sys.argv[1]; recs = []; summ = None; files = 0
for i in range(4):
    j = json.load(open(f'{pfx}.shard{i}.json')); recs += j['records']; files += j['summary']['files']; summ = j['summary']
recs.sort(key=lambda r: (r['dir'], r['file'], r.get('d', -1), r.get('g', -1), r.get('v', -1)))
c = collections.Counter(r['status'] for r in recs)
summ.update({'files': files, 'cases': len(recs), 'status': dict(c),
             'skipReasons': dict(collections.Counter(re.sub(r'0x[0-9a-f]+', 'N', r['why'])[:90] for r in recs if r['status'] == 'skip').most_common()),
             'perDir': {d: dict(collections.Counter(r['status'] for r in recs if r['dir'] == d)) for d in sorted({r['dir'] for r in recs})}})
json.dump({'summary': summ, 'records': recs}, open(f'{pfx}.json', 'w'))
for i in range(4): os.remove(f'{pfx}.shard{i}.json')
print(json.dumps(summ, indent=1))
