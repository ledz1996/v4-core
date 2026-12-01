"""Summarize a `forge test --json` file: counts and the names of failing tests."""
import json, sys
raw = open(sys.argv[1]).read()
i = raw.find('{')
d = json.loads(raw[i:])
p = f = 0; fails = []
for suite, s in d.items():
    for name, r in s.get("test_results", {}).items():
        if r.get("status") == "Success": p += 1
        else:
            f += 1; fails.append((suite.split(":")[-1] + "." + name, (r.get("reason") or "")[:160]))
print(json.dumps({"passed": p, "failed": f, "failing": sorted(fails)}, indent=1))
