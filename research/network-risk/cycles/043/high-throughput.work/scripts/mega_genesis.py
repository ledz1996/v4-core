"""Read the MegaETH mainnet genesis file shipped with the stateless validator. Usage: python3 -I mega_genesis.py <genesis.json>"""
import json, sys
g = json.load(open(sys.argv[1]))
print("top keys", list(g.keys()))
print(json.dumps(g["config"], indent=1)[:3000])
al = g.get("alloc", {})
print("alloc accounts", len(al))
withcode = {a: v for a, v in al.items() if v.get("code") not in (None, "", "0x")}
print("with code", len(withcode))
codes = {}
for a, v in withcode.items():
    codes.setdefault(v["code"], []).append(a)
print("distinct codes", len(codes))
for c, addrs in sorted(codes.items(), key=lambda kv: -len(kv[1])):
    print(len(c) // 2 - 1, "bytes", len(addrs), "accounts", sorted(addrs)[:3], "...")
bal = [(a, int(v.get("balance", "0x0"), 16)) for a, v in al.items() if int(v.get("balance", "0x0"), 16)]
print("accounts with balance", len(bal), sorted(bal, key=lambda x: -x[1])[:10])
for k in g:
    if k not in ("alloc", "config"): print(k, str(g[k])[:120])
