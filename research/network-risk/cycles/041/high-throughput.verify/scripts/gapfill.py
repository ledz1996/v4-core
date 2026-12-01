# Refill gaps of a logscan.py output by rerunning each gap with a smaller chunk; writes <in>.filled.json
import sys, json, subprocess, os
inp, ch = sys.argv[1], sys.argv[2]
d = json.load(open(inp)); here = os.path.dirname(os.path.abspath(__file__))
t0 = None
newgaps = []; extra = []
for a, b, err in d['gaps']:
    tmp = inp + f'.gap{a}.json'
    topics = sys.argv[3:5] if len(sys.argv) > 3 else ['null', 'null']
    subprocess.run([sys.executable, '-I', os.path.join(here, 'logscan.py'), d['url'], sys.argv[5] if len(sys.argv)>5 else '', str(a), str(b), ch, tmp] + topics, check=True)
    g = json.load(open(tmp)); newgaps += g['gaps']; extra += g['logs']; os.remove(tmp)
d['logs'] += extra; d['gaps'] = newgaps; d['refilledWithChunk'] = int(ch)
json.dump(d, open(inp.replace('.json', '.filled.json'), 'w'))
print('remaining gaps', len(newgaps), 'logs', len(d['logs']))
