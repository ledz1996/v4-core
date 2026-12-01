"""Read-only calls on one chain at one recent block (endpoint answers, grade D).
1. balanceOf(PoolManager) at every candidate address, with the PoolManager's native balance overridden to 1 wei and to
   a second distinct value. A face would return two values that follow the override.
2. A reader contract placed by state override reads BALANCE(PoolManager), calls a helper that holds 1e18 wei and runs
   SELFDESTRUCT(PoolManager), and reads BALANCE(PoolManager) again.
3. The same reader with a helper that sends 1 wei to the PoolManager by a plain CALL with empty calldata.
4. ArbInfo.getBalance(PoolManager), ArbSys.arbOSVersion(), ArbOwnerPublic native token getters, the wrapped native
   token the PositionManager names, ArbGasInfo.getMinimumGasPrice().
Output raw/probe_<chainId>.json. Run: python3 -I scripts/probe.py <chainId>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
POSM = {42161: "0xd88f38f930b7952f2db2432cb002e7abbf3dd869", 4663: "0x58daec3116aae6d93017baaea7749052e8a04fa7", 99901: "0x1d1c51b9d07fd27d36412a2b66cc23d19eb3e518"}
def sel(sig): return "0x" + keccak(sig.encode())[:4].hex()
def a(n): return "0x%040x" % n
def main(cid):
    u = EP[cid][0]; pm = PM[cid]; out = {"chainId": cid, "endpoint": u}
    head = int(rpc(u, "eth_blockNumber", []), 16) - 3; tag = hex(head); h = rpc(u, "eth_getBlockByNumber", [tag, False])
    out["block"] = {"number": head, "hash": h["hash"]}
    real = int(rpc(u, "eth_getBalance", [pm, tag]), 16); out["poolManagerBalanceWei"] = str(real)
    weth = rpc_try(u, "eth_call", [{"to": POSM[cid], "data": sel("WETH9()")}, tag]); out["positionManager.WETH9()"] = weth.get("ok", weth.get("err", "")[:160])
    cands = [a(i) for i in range(1, 0x12)] + [a(0x100)] + [a(i) for i in range(0x64, 0x75)] + [a(0xff), a(0xc8), a(0xc9), a(0xa4b05),
             "0xa4b05fffffffffffffffffffffffffffffffffff", "0xa4b0500000000000000000000000000000000001", "0xa4b00000000000000000000000000000000000f6",
             "0x0000f90827f1c53a10cb7a02335b175320002935", "0x000f3df6d732807ef1319fb7b8bb8522d0beac02", "0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000",
             "0x4200000000000000000000000000000000000006", a(0x1010), a(0x800a), a(0), "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", pm]
    if "ok" in weth and len(weth["ok"]) == 66: cands.append("0x" + weth["ok"][26:])
    if cid == 42161: cands.append("0x82af49447d8a07e3bd95bd0d56f35241523fbab1")
    data = sel("balanceOf(address)") + pm[2:].rjust(64, "0"); v1, v2 = 1, 123456789 * 10**18 + 987654321
    rows = []
    for c in cands:
        row = {"address": c}
        for name, v in (("withBalance1Wei", v1), ("withBalanceV2", v2)):
            r = rpc_try(u, "eth_call", [{"to": c, "data": data, "gas": hex(300000)}, tag, {pm: {"balance": hex(v)}}], tries=2)
            row[name] = r["ok"] if "ok" in r else "revert or error: " + r["err"][-110:]
        ok = lambda x: x.startswith("0x") and len(x) == 66
        row["followsNativeBalance"] = bool(ok(row["withBalance1Wei"]) and ok(row["withBalanceV2"]) and row["withBalance1Wei"] != row["withBalanceV2"])
        rows.append(row)
    out["balanceOfScan"] = rows; out["scanValuesWei"] = [str(v1), str(v2)]
    R = "0x00000000000000000000000000000000c0ffee01"; H = "0x00000000000000000000000000000000c0ffee02"
    reader = "0x73" + pm[2:] + "31600052" + "6000600060006000600073" + H[2:] + "5af1" + "604052" + "73" + pm[2:] + "31602052" + "60606000f3"
    def run(hcode, label):
        r = rpc_try(u, "eth_call", [{"to": R, "data": "0x", "gas": hex(2000000)}, tag, {R: {"code": reader}, H: {"code": hcode, "balance": hex(10**18)}}])
        if "ok" not in r: out[label] = r["err"][:200]; return
        x = r["ok"][2:]; b, af, s = int(x[:64], 16), int(x[64:128], 16), int(x[128:192], 16)
        out[label] = {"poolManagerBalanceBeforeWei": str(b), "poolManagerBalanceAfterWei": str(af), "changeWei": str(af - b), "helperCallSucceeded": bool(s)}
    run("0x73" + pm[2:] + "ff", "selfdestructToPoolManager")
    run("0x6000600060006000600173" + pm[2:] + "5af160005260206000f3", "plainCallOf1WeiFromHelper_helperReturnsItsCallFlag")
    # the helper's own view of the plain call
    r = rpc_try(u, "eth_call", [{"to": H, "data": "0x", "gas": hex(2000000)}, tag, {H: {"code": "0x6000600060006000600173" + pm[2:] + "5af160005260206000f3", "balance": hex(10**18)}}])
    out["plainCallOf1WeiToPoolManagerSucceeded"] = (int(r["ok"], 16) == 1) if "ok" in r else r["err"][:160]
    r = rpc_try(u, "eth_call", [{"from": H, "to": pm, "data": sel("settle()"), "value": "0x1"}, tag, {H: {"balance": hex(10**18)}}]); out["settleWithValueOutsideUnlock"] = r.get("ok", r.get("err", "")[-160:])
    for name, to, sig, arg in (("ArbInfo.getBalance(PoolManager)", a(0x65), "getBalance(address)", pm[2:].rjust(64, "0")), ("ArbSys.arbOSVersion()", a(0x64), "arbOSVersion()", ""),
                               ("ArbOwnerPublic.getNativeTokenManagementFrom()", a(0x6b), "getNativeTokenManagementFrom()", ""),
                               ("ArbOwnerPublic.getAllNativeTokenOwners()", a(0x6b), "getAllNativeTokenOwners()", ""),
                               ("ArbGasInfo.getMinimumGasPrice()", a(0x6c), "getMinimumGasPrice()", ""),
                               ("ArbNativeTokenManager.mintNativeToken(1) from an ordinary address", a(0x73), "mintNativeToken(uint256)", "1".rjust(64, "0"))):
        r = rpc_try(u, "eth_call", [{"from": H, "to": to, "data": sel(sig) + arg, "gas": hex(300000)}, tag]); out[name] = r.get("ok", "revert or error: " + r.get("err", "")[-140:])
    save(f"probe_{cid}.json", out)
    for r in rows:
        if r["followsNativeBalance"] or not r["withBalance1Wei"].startswith("revert"): print(r)
    print(sum(1 for r in rows if r["withBalance1Wei"].startswith("revert")), "of", len(rows), "revert or error")
    print(json.dumps({k: v for k, v in out.items() if k != "balanceOfScan"}, indent=1))
main(int(sys.argv[1]))
