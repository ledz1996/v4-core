"""Dynamic check beside the static scan. For one chain, call balanceOf(PoolManager) at every distinct coded system address
(one representative per code hash and implementation), at the precompile addresses and at the client-defined native
precompile addresses, twice: with the PoolManager's native balance overridden to 1 wei and to 0x1234567890abcdef1234 wei.
An address is a native face candidate when the two answers differ. Also: SELFDESTRUCT into the PoolManager, a plain value
call to the PoolManager, and WETH balanceOf before and after the forced credit, all in read-only calls.
usage: python3 -I scripts/faces.py <chainId> [endpoint-index]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
cid = int(sys.argv[1]); c = CHAINS[cid]; url = c["rpc"][int(sys.argv[2]) if len(sys.argv) > 2 else 0]
pm = c["pm"]
sc = load(f"state_scan_{cid}.json")
V1, V2 = 1, 0x1234567890abcdef1234
reps = {}
for a, v in sc["info"].items():
    reps.setdefault((v["codeHash"], v.get("implementation")), a)
targets = {a: "coded system address" for a in reps.values()}
for i in list(range(1, 0x12)) + [0x100]:
    targets.setdefault("0x" + i.to_bytes(20, "big").hex(), "precompile address")
targets.setdefault("0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000", "LegacyERC20ETH address")
for i in (0x22, 0x23, 0x24, 0x25, 0x29, 0x2a, 0x42):
    targets.setdefault("0x42000000000000000000000000000000000000" + "%02x" % i, "predeploy")
if cid == 8453:
    for a, w in [("0x8453000000000000000000000000000000000001", "Base activation registry precompile"),
                 ("0x8453000000000000000000000000000000000002", "Base policy registry precompile"),
                 ("0xb20f000000000000000000000000000000000000", "Base B-20 factory precompile"),
                 ("0x813000000000000000000000000000000000aa02", "Base TxContext precompile"),
                 ("0xb200000000000000000000000000000000000000", "B-20 prefix, asset variant, zero id"),
                 ("0xb200000000000000000000010000000000000000", "B-20 prefix, stablecoin variant, zero id")]:
        targets.setdefault(a, w)
fb = rpc(url, "eth_getBlockByNumber", ["latest", False]); blk = fb["number"]
data = "0x70a08231" + pm[2:].rjust(64, "0")
def call(to, bal):
    try:
        return rpc(url, "eth_call", [{"to": to, "data": data, "gas": hex(3_000_000)}, blk, {pm: {"balance": hex(bal)}}], retries=4)
    except RpcError as e:
        return "ERR " + str(e)[:90]
rows, cands = [], []
real = int(rpc(url, "eth_getBalance", [pm, blk]), 16)
for a, why in targets.items():
    time.sleep(0.15 if cid in (57073, 1868, 8453) else 0.03)
    r1, r2 = call(a, V1), call(a, V2)
    row = {"address": a, "why": why, "codeLen": sc["info"].get(a, {}).get("codeLen", 0), "withBalance1": r1[:140], "withBalance2": r2[:140], "differs": r1 != r2}
    rows.append(row)
    if r1 != r2: cands.append(row)
out = {"chainId": cid, "url": url, "block": int(blk, 16), "blockHash": fb["hash"], "poolManager": pm, "poolManagerBalanceWei": str(real),
       "targets": len(rows), "candidates": cands, "rows": rows}
print(cid, "block", int(blk, 16), "targets", len(rows), "answers that follow the PoolManager balance:", [(x["address"], x["withBalance1"], x["withBalance2"]) for x in cands])

# forced credit by SELFDESTRUCT, in one read-only call
F = "0x00000000000000000000000000000000000f0ce1"; P = "0x00000000000000000000000000000000000f0ce2"; X = "0x00000000000000000000000000000000000f0ce3"
weth = "0x4200000000000000000000000000000000000006"
pmb = pm[2:]
def bal_of(tok, slot):  # staticcall tok.balanceOf(pm) -> mstore(slot)
    return ("6370a08231" + "60e01b" + "600052" + "73" + pmb + "600452" + "6020" + "6080" + "6024" + "6000" + "73" + tok[2:] + "5a" + "fa" + "50" + "608051" + "60" + "%02x" % slot + "52")
code_p = ("73" + pmb + "31" + "60c052"            # b0 = BALANCE(pm) -> mem[0xc0]
          + bal_of(weth, 0xe0)                    # weth.balanceOf(pm) before -> mem[0xe0]
          + "6000600060006000600073" + F[2:] + "5af1" + "61010052"   # call F -> success at 0x100
          + "73" + pmb + "31" + "61012052"        # b1 -> 0x120
          + bal_of(weth, 0x40)                    # after -> mem[0x40] (scratch moved below)
          + "604051" + "61014052"
          + "60a060c0f3")
code_f = "73" + pmb + "ff"
try:
    r = rpc(url, "eth_call", [{"to": P, "gas": hex(1_000_000)}, blk,
            {P: {"code": "0x" + code_p}, F: {"code": "0x" + code_f, "balance": hex(10**18)}}])
    w = [int(r[2 + 64 * i: 66 + 64 * i], 16) for i in range(5)]
    out["selfdestruct"] = {"pmBalanceBefore": str(w[0]), "wethBalanceOfPmBefore": str(w[1]), "callSucceeded": w[2], "pmBalanceAfter": str(w[3]),
                           "wethBalanceOfPmAfter": str(w[4]), "delta": str(w[3] - w[0])}
except Exception as e:
    out["selfdestruct"] = {"error": str(e)[:200]}
print("  selfdestruct:", out["selfdestruct"])
for nm, dat in [("plainValueCall", "0x"), ("settleWithValue", "0x11da60b4")]:
    try:
        r = rpc(url, "eth_call", [{"from": X, "to": pm, "value": "0x1", "data": dat, "gas": hex(1_000_000)}, blk, {X: {"balance": hex(10**18)}}])
        out[nm] = "returned " + r[:74]
    except Exception as e:
        out[nm] = "reverted: " + str(e)[:160]
    print(" ", nm, out[nm])
save(f"faces_{cid}.json", out)
