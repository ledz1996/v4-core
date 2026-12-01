import json, sys
d = json.load(open(sys.argv[1])); r = d["result"]
print({k: r[k] for k in ("chain", "block", "poolManager", "nativeBalanceWei", "counts")})
print("selfdestruct", r["selfdestruct"]); print("plainValueCall", r["plainValueCall"])
print("follows", r["follows"])
from collections import Counter
c = Counter((x["codeLen"] > 0, x["balanceOf"][:60]) for x in d["rows"])
for k, v in c.most_common(): print(v, k)
for x in d["rows"]:
    if x["codeLen"] or x["balanceOf"] not in ("0x",): 
        if x["codeLen"] or not x["what"].startswith(("OP predeploy", "low address")): print(x["address"], x["codeLen"], x["what"], "|", x["balanceOf"][:70], "|", x["balanceOfWithMarker"][:70])
