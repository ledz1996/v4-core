"""The wrapped native token the PositionManager names on each chain: prove its account at the block of
raw/state_<chainId>.json (a fresh block for 4663), fetch the code, check keccak(code) against the proven code hash,
follow an EIP-1967 implementation slot by storage proof, and disassemble linearly: does BALANCE (0x31) occur, does
SELFBALANCE (0x47) occur, is the balanceOf selector compared in the code.
Output raw/wrapped_<chainId>.json. Run: python3 -I scripts/wrapped.py <chainId>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
PROOF_EP = {42161: "https://api.zan.top/arb-one"}
IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
def ops(code):
    i = 0; seen = {}; push4 = set()
    while i < len(code):
        op = code[i]
        if 0x60 <= op <= 0x7f:
            n = op - 0x5f
            if n == 4: push4.add(code[i + 1:i + 5].hex())
            i += n
        seen[op] = seen.get(op, 0) + 1; i += 1
    return seen, push4
def main(cid):
    u = EP[cid][0]; pu = PROOF_EP.get(cid, u); pr = json.load(open(os.path.join(W, "raw", f"probe_{cid}.json")))
    weth = "0x" + pr["positionManager.WETH9()"][26:]; st = json.load(open(os.path.join(W, "raw", f"state_{cid}.json")))["block"]
    if not st["tiedToRollup"]:
        n = int(rpc(u, "eth_blockNumber", []), 16) - 10; hh = rpc(u, "eth_getBlockByNumber", [hex(n), False]); assert header_hash(hh) == hh["hash"]
        st = {"number": n, "stateRoot": hh["stateRoot"], "tiedToRollup": False}
    tag = hex(st["number"]); out = {"chainId": cid, "wrappedNative": weth, "block": st["number"], "tiedToRollup": st["tiedToRollup"], "codes": []}
    todo = [weth]
    while todo:
        ad = todo.pop(0); p = rpc(pu, "eth_getProof", [ad, [IMPL], tag]); acc = verify_account(st["stateRoot"], ad, p)
        code = hb(rpc(pu, "eth_getCode", [ad, tag])); assert "0x" + keccak(code).hex() == acc["codeHash"]
        impl = verify_storage(acc["storageRoot"], IMPL, p["storageProof"][0]); seen, push4 = ops(code)
        out["codes"].append({"address": ad, "codeLen": len(code), "codeHash": acc["codeHash"], "nativeBalanceWei": str(acc["balance"]),
                             "implementationSlot": "0x%040x" % impl if impl else "", "BALANCE": seen.get(0x31, 0), "SELFBALANCE": seen.get(0x47, 0),
                             "DELEGATECALL": seen.get(0xf4, 0), "hasBalanceOfSelector": "70a08231" in push4})
        if impl and len(out["codes"]) < 3: todo.append("0x%040x" % impl)
    save(f"wrapped_{cid}.json", out); print(json.dumps(out, indent=1))
main(int(sys.argv[1]))
