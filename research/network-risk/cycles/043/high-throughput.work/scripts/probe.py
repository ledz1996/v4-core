"""Read-only probes of one chain. Usage: python3 probe.py <chain> <rpc> <poolManager> <out.json> <blockTag>
1. code length and hash at the candidate addresses
2. balanceOf(PoolManager) at each candidate, plain and with the PoolManager balance overridden to a marker value
3. SELFDESTRUCT with the PoolManager as beneficiary inside a state override call
4. a plain value call to the PoolManager with empty calldata"""
import sys, json
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from htlib import rpc, batch, keccak, h2b
chain, url, pm, out, tag = sys.argv[1:6]
pm = pm.lower()
MARK = 0x1234567890abcdef1234567  # marker native balance for the override, about 3.5e26 wei
cands = {}
for i in list(range(0, 0x20)) + [0x100, 0x101]: cands["0x%040x" % i] = "low address %#x" % i
if chain == "monad":
    cands["0x%040x" % 0x1000] = "staking precompile"
    cands["0x%040x" % 0x1001] = "reserve balance precompile"
    for i in range(0x1002, 0x1010): cands["0x%040x" % i] = "next to system range %#x" % i
    cands["0x" + "ee" * 20] = "address named in RPC-only native transfer logs"
    cands["0x6f49a8f621353f12378d0046e7d7e4b9b249dc9e"] = "SYSTEM_SENDER of system transactions"
    cands["0x" + "fee5" * 10] = "PRIORITY_FEE_DIST_ADDRESS"
if chain == "mega":
    for i in range(0, 0x800): cands["0x4200000000000000000000000000000000000%03x" % i] = "OP predeploy namespace %#x" % i
    for i in range(0, 0x20): cands["0x63420000000000000000000000000000000000%02x" % i] = "MegaETH system namespace %#x" % i
    cands["0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000"] = "LegacyERC20ETH address of OP Stack"
    cands["0xa887dcb9d5f39ef79272801d05abdf707cfbbd1d"] = "MEGA_SYSTEM_ADDRESS"
    cands["0x000f3df6d732807ef1319fb7b8bb8522d0beac02"] = "EIP-4788 beacon roots"
    cands["0x0000f90827f1c53a10cb7a02335b175320002935"] = "EIP-2935 history"
extra = [a.lower() for a in sys.argv[6:]]
for a in extra: cands[a] = "named on the command line"
addrs = list(cands)
codes = batch(url, [("eth_getCode", [a, tag]) for a in addrs])
bo = "0x70a08231" + "0" * 24 + pm[2:]
nat = int(rpc(url, "eth_getBalance", [pm, tag])["result"], 16)
plain = batch(url, [("eth_call", [{"to": a, "data": bo}, tag]) for a in addrs])
over = batch(url, [("eth_call", [{"to": a, "data": bo}, tag, {pm: {"balance": hex(MARK)}}]) for a in addrs])
rows = []
def val(r):
    if "error" in r: return "error: " + str(r["error"].get("message"))[:120]
    return r["result"]
for a, c, p, o in zip(addrs, codes, plain, over):
    code = c.get("result") or "0x"
    cb = h2b(code)
    row = {"address": a, "what": cands[a], "codeLen": len(cb), "codeKeccak": "0x" + keccak(cb).hex() if cb else "", "balanceOf": val(p), "balanceOfWithMarker": val(o)}
    hit = False
    for v in (row["balanceOf"], row["balanceOfWithMarker"]):
        if v.startswith("0x") and len(v) >= 66:
            n = int(v[:66], 16)
            for target in (nat, MARK):
                for d in range(0, 19):
                    if n != 0 and n == target // 10 ** d: hit = True
    row["followsNative"] = hit
    row["answerChangedWithMarker"] = row["balanceOf"] != row["balanceOfWithMarker"]
    rows.append(row)
res = {"chain": chain, "rpc": url, "block": tag, "poolManager": pm, "nativeBalanceWei": nat, "marker": MARK,
       "withCode": [r for r in rows if r["codeLen"]],
       "nonEmptyAnswer": [r for r in rows if r["balanceOf"] not in ("0x",) and not r["codeLen"]],
       "follows": [r for r in rows if r["followsNative"] or r["answerChangedWithMarker"]],
       "counts": {"candidates": len(rows), "withCode": sum(1 for r in rows if r["codeLen"]), "errors": sum(1 for r in rows if r["balanceOf"].startswith("error"))}}
# SELFDESTRUCT probe: X holds 1 ether, reads BALANCE(pm), calls Y with 1 ether, Y runs SELFDESTRUCT(pm), X reads BALANCE(pm) again.
X = "0x00000000000000000000000000000000c0de0043"; Y = "0x00000000000000000000000000000000c0de0044"
ycode = "0x73" + pm[2:] + "ff"
xcode = ("0x73" + pm[2:] + "31" + "5f52"            # mstore(0, balance(pm))
         + "5f5f5f5f" + "670de0b6b3a7640000" + "73" + Y[2:] + "5a" + "f1" + "604052"  # mstore(0x40, call(gas, Y, 1e18, 0,0,0,0))
         + "73" + pm[2:] + "31" + "602052"           # mstore(0x20, balance(pm))
         + "60605ff3")
r = rpc(url, "eth_call", [{"from": "0x00000000000000000000000000000000000c0ffe", "to": X, "gas": hex(2_000_000)}, tag, {X: {"code": xcode, "balance": hex(10 ** 18)}, Y: {"code": ycode}}])
sd = {"raw": r.get("result") or r.get("error")}
if isinstance(sd["raw"], str) and len(sd["raw"]) == 2 + 192:
    w = sd["raw"][2:]
    b0, b1, ok = int(w[:64], 16), int(w[64:128], 16), int(w[128:], 16)
    sd.update({"before": b0, "after": b1, "delta": b1 - b0, "callSucceeded": ok})
res["selfdestruct"] = sd
# plain value call with empty calldata to the PoolManager
F = "0x00000000000000000000000000000000000c0ffe"
r = rpc(url, "eth_call", [{"from": F, "to": pm, "value": "0x1"}, tag, {F: {"balance": hex(10 ** 18)}}])
res["plainValueCall"] = r.get("result") if "result" in r else r.get("error")
# value call through X to see the balance afterwards when the call fails
json.dump({"result": res, "rows": rows}, open(out, "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k not in ("withCode",)}, indent=1)[:6000])
print("with code:")
for r in res["withCode"]: print(" ", r["address"], r["codeLen"], r["what"], "balanceOf:", r["balanceOf"][:80], "| marker:", r["balanceOfWithMarker"][:80])
