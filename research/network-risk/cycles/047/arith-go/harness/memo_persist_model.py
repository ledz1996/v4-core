# Model-level check of bor's mulmod memo (core/vm/mulmod_memo.go) when the EVM instance is reused across calls,
# as in block processing: all cases run through ONE memo state in shuffled orders, compared with the specification.
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe, evm, u256go as G
cases = [json.loads(l) for l in open(sys.argv[1])]
def parse(c):
    return [a if isinstance(a, bool) else ([int(x) for x in a] if isinstance(a, list) else int(a)) for a in c['args']]
res = []
for seed in (1, 2, 3):
    order = list(cases); random.Random(seed).shuffle(order)
    ops = evm.GoOps('v132', 'bor'); ops.reset()
    bad = 0; hits = misses = 0
    for c in order:
        G.TAGS = set()
        k, d = evm.run(probe.CODE, probe.calldata(c['fn'], parse(c)), ops, reset=False)
        hits += 'bor.memo_hit' in G.TAGS; misses += 'bor.memo_miss' in G.TAGS
        G.TAGS = None
        bad += [k, d.hex()] != c['expect']
    res.append({'shuffle_seed': seed, 'cases': len(order), 'mismatch_vs_spec': bad, 'calls_with_memo_hit': hits, 'calls_with_memo_miss': misses})
    print(json.dumps(res[-1]), flush=True)
# planted fault under persistence
G.FAULT.add('bor_memo_cmp_top_limb')
order = list(cases); random.Random(1).shuffle(order)
ops = evm.GoOps('v132', 'bor'); ops.reset(); bad = 0
for c in order:
    try:
        k, d = evm.run(probe.CODE, probe.calldata(c['fn'], parse(c)), ops, reset=False)
        bad += [k, d.hex()] != c['expect']
    except Exception:
        bad += 1
G.FAULT.clear()
res.append({'planted_fault': 'bor_memo_cmp_top_limb (persisting memo)', 'cases_exposing_fault': bad})
print(json.dumps(res[-1]))
json.dump(res, open(sys.argv[2], 'w'), indent=1)
