"""Read forge output for the Nitro precompile interfaces (nitro-precompile-interfaces at 7e88c8cc) and list every
method selector per precompile. Flag ERC-20 selectors. Output raw/precompile_selectors.json.
Run: python3 -I scripts/precompile_selectors.py"""
import json, os, glob, sys
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDR = {"ArbSys": "0x64", "ArbInfo": "0x65", "ArbAddressTable": "0x66", "ArbBLS": "0x67", "ArbFunctionTable": "0x68",
        "ArbosTest": "0x69", "ArbOwnerPublic": "0x6b", "ArbGasInfo": "0x6c", "ArbAggregator": "0x6d",
        "ArbRetryableTx": "0x6e", "ArbStatistics": "0x6f", "ArbOwner": "0x70", "ArbWasm": "0x71", "ArbWasmCache": "0x72",
        "ArbNativeTokenManager": "0x73", "ArbFilteredTransactionsManager": "0x74", "ArbDebug": "0xff", "ArbosActs": "0xa4b05"}
ERC20 = {"70a08231": "balanceOf(address)", "a9059cbb": "transfer(address,uint256)", "23b872dd": "transferFrom(address,address,uint256)",
         "095ea7b3": "approve(address,uint256)", "18160ddd": "totalSupply()", "dd62ed3e": "allowance(address,address)",
         "313ce567": "decimals()", "d0e30db0": "deposit()", "2e1a7d4d": "withdraw(uint256)"}
out = {}; hits = []
for name, a in sorted(ADDR.items(), key=lambda x: int(x[1], 16)):
    p = os.path.join(W, "build/ifaces/out", name + ".sol", name + ".json")
    j = json.load(open(p))
    mi = j.get("methodIdentifiers", {})
    assert "methodIdentifiers" in j, name
    pay = {f["name"] for f in j["abi"] if f.get("type") == "function" and f.get("stateMutability") == "payable"}
    out[name] = {"address": a, "methods": mi, "payable": sorted(pay)}
    for sig, sel in mi.items():
        if sel in ERC20: hits.append({"precompile": name, "signature": sig, "selector": sel})
res = {"interfacesCommit": "7e88c8cc53c2e96201a23c638f1536557b9cb68b", "precompiles": out, "erc20SelectorHits": hits,
       "totalMethods": sum(len(v["methods"]) for v in out.values())}
json.dump(res, open(os.path.join(W, "raw/precompile_selectors.json"), "w"), indent=1)
for n, v in out.items(): print(v["address"], n, len(v["methods"]), "payable:", v["payable"])
print("total", res["totalMethods"], "erc20 hits", hits)
