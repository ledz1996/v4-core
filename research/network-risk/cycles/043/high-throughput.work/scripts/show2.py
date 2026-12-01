import json, sys
from collections import Counter
d = json.load(open(sys.argv[1])); r = d["result"]
print({k: r[k] for k in ("chain", "block", "poolManager", "nativeBalanceWei", "counts")})
print("selfdestruct", r["selfdestruct"]); print("plainValueCall", r["plainValueCall"])
print("follows", [(x["address"], x["balanceOf"][:70], x["balanceOfWithMarker"][:70]) for x in r["follows"]])
c = Counter((x["codeLen"], x["codeKeccak"][:18], x["balanceOf"][:50]) for x in d["rows"])
for k, v in c.most_common(40): print(v, k)
print("rows with a distinct code or a non-error answer:")
common = {k[1] for k, v in c.items() if v > 20}
for x in d["rows"]:
    if (x["codeLen"] and x["codeKeccak"][:18] not in common) or (x["balanceOf"].startswith("0x") and x["balanceOf"] != "0x"):
        print(x["address"], x["codeLen"], x["codeKeccak"][:18], x["what"], "|", x["balanceOf"][:70], "|", x["balanceOfWithMarker"][:70])
