# Decode ModifyLiquidity logs (data: int24 tickLower, int24 tickUpper, int256 liquidityDelta, bytes32 salt); report max |delta| and >= 2^96.
import sys, json
d = json.load(open(sys.argv[1]))
def s(x): x=int(x,16); return x-(1<<256) if x>>255 else x
rows=[]
for l in d['logs']:
    w=[l['data'][2+64*i:66+64*i] for i in range(4)]
    rows.append((abs(s(w[2])), int(l['blockNumber'],16), l['topics'][1], s(w[0]), s(w[1]), s(w[2])))
rows.sort(reverse=True)
print("logs", len(rows), "gaps", len(d['gaps']), "max|dL|", rows[0][0] if rows else 0, "max/2^96", rows[0][0]/2**96 if rows else 0, ">=2^96", sum(r[0]>=2**96 for r in rows))
for r in rows[:3]: print(r[1:])
