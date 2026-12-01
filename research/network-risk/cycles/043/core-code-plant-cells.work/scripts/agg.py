"""Aggregate the sliced enumeration logs. Usage: python3 scripts/agg.py <outfile>"""
import re, glob, json, sys
def agg(pattern, per_contract=False):
    out = {}
    files = sorted(glob.glob(pattern)); fails = 0
    for f in files:
        t = open(f).read()
        if "[FAIL" in t: fails += 1
        cur = "all"
        for line in t.splitlines():
            m = re.match(r"Ran \d+ tests? for .*:(\w+)", line)
            if m and per_contract: cur = m.group(1)
            m = re.match(r"\s+(.*?): (-?[0-9.]+)$", line)
            if m:
                k, v = m.group(1), m.group(2)
                d = out.setdefault(cur, {})
                if any(x in k for x in ("largest", "index", "length", "fixed", "unit in wei", "left out")):
                    d[k] = max(d.get(k, 0.0), float(v))
                else:
                    d[k] = d.get(k, 0) + float(v)
    return {"files": len(files), "filesWithAFailedTest": fails, "totals": out}
res = {
 "A2Enum length 3 (25 slices)": agg("logs/a2enum3/p*.log"),
 "A2Enum length 4 (625 slices)": agg("logs/a2enum4/p*.log"),
 "A3FeeEnum length 4 without forced sends (13 slices)": agg("logs/a3enum4nf/p*.log", True),
 "A3FeeEnum length 5 (169 slices)": agg("logs/a3enum5/p*.log", True),
 "A3FeeEnum length 4 (one run)": agg("logs/ex.A3FeeEnum.len4.shared.log", True),
}
json.dump(res, open(sys.argv[1], "w"), indent=1)
print(json.dumps(res, indent=1))
