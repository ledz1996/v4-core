"""MegaETH: read every predeploy proxy's implementation slot, fetch the code of each implementation and of the non-proxy accounts, and read the code:
selectors compared in the dispatcher, BALANCE and SELFBALANCE opcodes, balanceOf selector. Usage: python3 mega_predeploys.py <rpc> <block> <out.json> [second rpc]"""
import sys, json
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from htlib import rpc, batch, keccak, h2b
url, tag, out = sys.argv[1:4]
IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
ADMIN = "0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103"
pre = ["0x4200000000000000000000000000000000000%03x" % i for i in range(0x800)]
sysaddr = ["0x63420000000000000000000000000000000000%02x" % i for i in range(1, 7)]
others = ["0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000", "0xa887dcb9d5f39ef79272801d05abdf707cfbbd1d", "0x000f3df6d732807ef1319fb7b8bb8522d0beac02", "0x0000f90827f1c53a10cb7a02335b175320002935"]
slots = batch(url, [("eth_getStorageAt", [a, IMPL, tag]) for a in pre])
impl = {}
for a, s in zip(pre, slots):
    v = s.get("result") or "0x" + "0" * 64
    if int(v, 16): impl[a] = "0x" + v[-40:]
print("predeploys with an implementation slot set:", len(impl))
targets = pre + sysaddr + others + sorted(set(impl.values()))
codes = batch(url, [("eth_getCode", [a, tag]) for a in targets])
code = {a: h2b(c.get("result") or "0x") for a, c in zip(targets, codes)}
def disasm(b):
    i = 0; ops = []
    while i < len(b):
        op = b[i]
        if 0x60 <= op <= 0x7f:
            n = op - 0x5f; ops.append((i, op, b[i + 1:i + 1 + n])); i += 1 + n
        else:
            ops.append((i, op, b"")); i += 1
    return ops
def read(b):
    ops = disasm(b)
    sels = set()
    for k, (pc, op, arg) in enumerate(ops):
        if op == 0x63 and k + 1 < len(ops):  # PUSH4 x then EQ / or DUP, EQ / GT / LT used by dispatchers
            nxt = [o for _, o, _ in ops[k + 1:k + 3]]
            if 0x14 in nxt or 0x10 in nxt or 0x11 in nxt: sels.add(arg.hex())
    names = {0x31: "BALANCE", 0x47: "SELFBALANCE", 0xff: "SELFDESTRUCT", 0xf4: "DELEGATECALL", 0xf1: "CALL", 0xf2: "CALLCODE"}
    cnt = {}
    for pc, op, arg in ops:
        if op in names: cnt[names[op]] = cnt.get(names[op], 0) + 1
    return {"selectors": sorted(sels), "ops": cnt, "hasBalanceOfSelector": "70a08231" in sels, "hasTransferSelector": "a9059cbb" in sels}
byhash = {}
for a in targets:
    b = code[a]
    if not b: continue
    h = "0x" + keccak(b).hex()
    e = byhash.setdefault(h, {"len": len(b), "addresses": [], "read": read(b)})
    e["addresses"].append(a)
res = {"rpc": url, "block": tag, "implSlots": impl, "noCode": [a for a in sysaddr + others if not code[a]] , "predeploysWithoutCode": sum(1 for a in pre if not code[a]),
       "codes": {h: {"len": e["len"], "count": len(e["addresses"]), "first": e["addresses"][:4], "read": e["read"]} for h, e in byhash.items()}}
if len(sys.argv) > 4:
    u2 = sys.argv[4]
    sample = sysaddr + others + sorted(set(impl.values())) + list(impl.keys()) + ["0x4200000000000000000000000000000000000006"]
    c2 = batch(u2, [("eth_getCode", [a, tag]) for a in sample], chunk=20)
    same = sum(1 for a, c in zip(sample, c2) if h2b(c.get("result") or "0x") == code[a] and "result" in c)
    res["secondEndpoint"] = {"rpc": u2, "compared": len(sample), "equal": same, "errors": sum(1 for c in c2 if "result" not in c)}
json.dump({"result": res, "code": {a: "0x" + b.hex() for a, b in code.items() if b and a not in pre or a in impl or a.endswith("006")}}, open(out, "w"))
print("no code at:", res["noCode"], "| predeploy addresses without code:", res["predeploysWithoutCode"])
print("second endpoint:", res.get("secondEndpoint"))
for h, e in sorted(res["codes"].items(), key=lambda kv: -kv[1]["count"]):
    r = e["read"]
    print(h[:18], e["len"], "bytes x", e["count"], e["first"][0], "| ops", r["ops"], "| balanceOf", r["hasBalanceOfSelector"], "transfer", r["hasTransferSelector"], "| nsel", len(r["selectors"]))
print("impl map:"); 
for a, i in impl.items(): print(" ", a, "->", i, len(code.get(i, b"")))
