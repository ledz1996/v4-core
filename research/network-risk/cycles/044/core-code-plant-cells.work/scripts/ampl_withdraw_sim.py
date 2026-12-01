"""Read-only simulation (eth_call, no transaction) of the owner of PositionManager token 84710 removing all of its
liquidity and taking both currencies: once one block after the position was opened, once now. It is the honest
user's own withdrawal, sent from the owner's address in an eth_call. Grade D.
Usage: python3 -I ampl_withdraw_sim.py <scriptsdir> <out.json>"""
import sys, json, subprocess
sys.path.insert(0, sys.argv[1])
from rpc import call
URLS = ["https://gateway.tenderly.co/public/mainnet", "https://rpc.mevblocker.io"]
POSM = "0xbd216513d74c8cf14cf4747e6aaa6420ff64ee9e"; OWNER = "0x19f07554340df49739aa759db93b0c77c54cedcc"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"; AMPL = "0xd46ba6d942050d489dbd938a2c909a5d5039a161"
def cast(*a): return subprocess.run(["cast", *a], capture_output=True, text=True, check=True).stdout.strip()
LIQ = 20274757821041
p0 = cast("abi-encode", "f(uint256,uint256,uint128,uint128,bytes)", "84710", str(LIQ), "0", "0", "0x")
p1 = cast("abi-encode", "f(address,address,address)", USDC, AMPL, OWNER)
unlock = cast("abi-encode", "f(bytes,bytes[])", "0x0111", "[%s,%s]" % (p0, p1))
data = cast("calldata", "modifyLiquidities(bytes,uint256)", unlock, str(2**64))
out = {"calldata": data, "runs": []}
for url in URLS:
    for tag in (hex(23591763), "latest"):
        r = call(url, "eth_call", [{"from": OWNER, "to": POSM, "data": data}, tag], 120)
        e = {"rpc": url, "block": tag, "answer": r}
        if "error" in r:
            d = r["error"].get("data") or ""
            e["revertData"] = d if isinstance(d, str) else json.dumps(d)
            e["selector"] = e["revertData"][:10]
        out["runs"].append(e)
        print(url, tag, json.dumps(r)[:700])
for name in ("ERC20TransferFailed()", "NativeTransferFailed()", "WrappedError(address,bytes4,bytes,bytes)", "CurrencyNotSettled()", "NotApproved(address)", "DeadlinePassed(uint256)"):
    print(name, cast("sig", name))
json.dump(out, open(sys.argv[2], "w"), indent=1)
