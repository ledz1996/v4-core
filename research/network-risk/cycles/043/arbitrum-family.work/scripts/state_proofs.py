"""Account and ArbOS storage proofs of one chain at one block, walked against the state root of a header whose hash is
recomputed. For 42161 and 99901 the block is the one raw/anchor_<chainId>.json ties to the rollup; for 4663 the public
endpoint keeps about 100 blocks of state, so the block is head minus 20 and the header comes from the endpoint alone.
Output raw/state_<chainId>.json. Run: python3 -I scripts/state_proofs.py <chainId> [blockNumber]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
def a(n): return "0x%040x" % n
ARBOS = "0xa4b05fffffffffffffffffffffffffffffffffff"
CAND = {**{a(i): "Ethereum precompile slot 0x%02x" % i for i in range(1, 0x12)}, a(0x100): "P256VERIFY",
        **{a(i): "ArbOS precompile slot 0x%02x" % i for i in range(0x64, 0x75)}, a(0xff): "ArbDebug", a(0xc8): "NodeInterface (RPC only)",
        a(0xc9): "NodeInterfaceDebug (RPC only)", a(0xa4b05): "ArbosActs caller address", ARBOS: "ArbOS state account",
        "0xa4b0500000000000000000000000000000000001": "filtered transactions state account",
        "0xa4b00000000000000000000000000000000000f6": "L1 pricer funds pool",
        "0x0000f90827f1c53a10cb7a02335b175320002935": "EIP-2935 history storage",
        "0x000f3df6d732807ef1319fb7b8bb8522d0beac02": "EIP-4788 beacon roots address",
        "0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000": "OP Stack LegacyERC20ETH address",
        "0x4200000000000000000000000000000000000006": "OP Stack WETH address",
        "0x0000000000000000000000000000000000001010": "Polygon native face address",
        "0x000000000000000000000000000000000000800a": "ZK Stack base token address",
        "0x0000000000000000000000000000000000000000": "zero address"}
PROOF_EP = {42161: "https://api.zan.top/arb-one"}  # arb1.arbitrum.io keeps no state at the confirmed block; a proof needs no trust in its server
def root_slot(off, sub=b""):
    k = (off).to_bytes(32, "big"); return "0x" + (keccak(sub + k[:31])[:31] + k[31:]).hex()
SUB_NTO = keccak(b"" + bytes([10])); SUB_TF = keccak(b"" + bytes([11])); SUB_OWN = keccak(b"" + bytes([4]))
SLOTS = {"arbosVersion": root_slot(0), "upgradeVersion": root_slot(1), "upgradeTimestamp": root_slot(2), "networkFeeAccount": root_slot(3),
         "chainId": root_slot(4), "infraFeeAccount": root_slot(6), "nativeTokenEnabledFromTime": root_slot(8),
         "transactionFilteringEnabledFromTime": root_slot(9), "filteredFundsRecipient": root_slot(10), "collectTips": root_slot(11),
         "nativeTokenOwnersSize": root_slot(0, SUB_NTO), "transactionFilterersSize": root_slot(0, SUB_TF), "chainOwnersSize": root_slot(0, SUB_OWN)}
def main(cid, num=None):
    u = EP[cid][0]; pu = PROOF_EP.get(cid, u); out = {"chainId": cid, "headerEndpoint": u, "proofEndpoint": pu}
    anchored = False
    if num is None and os.path.exists(os.path.join(W, "raw", f"anchor_{cid}.json")) and cid != 4663:
        an = json.load(open(os.path.join(W, "raw", f"anchor_{cid}.json"))); num = an["l2"]["number"]; anchored = True
    if num is None: num = int(rpc(u, "eth_blockNumber", []), 16) - 20
    tag = hex(num); h = rpc(u, "eth_getBlockByNumber", [tag, False]); assert header_hash(h) == h["hash"]
    if anchored: assert h["hash"] == an["l2"]["hash"]
    out["block"] = {"number": num, "hash": h["hash"], "stateRoot": h["stateRoot"], "timestamp": int(h["timestamp"], 16), "mixHash": h["mixHash"],
                    "arbosVersionInMixHash": int(h["mixHash"][2 + 32:2 + 48], 16), "tiedToRollup": anchored}
    sr = h["stateRoot"]; accts = {}
    for addr, label in list(CAND.items()) + [(PM[cid], "PoolManager")]:
        slots = list(SLOTS.values()) if addr == ARBOS else []
        p = rpc(pu, "eth_getProof", [addr, slots, tag]); acc = verify_account(sr, addr, p)
        if acc is None: accts[addr] = {"label": label, "exists": False}; continue
        kind = "empty" if acc["codeHash"] == EMPTY_CODE else ("0xfe" if acc["codeHash"] == FE_CODE else "other")
        accts[addr] = {"label": label, "exists": True, "nonce": acc["nonce"], "balanceWei": str(acc["balance"]), "codeHash": acc["codeHash"], "code": kind,
                       "storageEmpty": acc["storageRoot"] == EMPTY_ROOT}
        if kind == "other":
            code = rpc(pu, "eth_getCode", [addr, tag]); accts[addr]["codeLen"] = len(code) // 2 - 1
            accts[addr]["codeMatchesProvenHash"] = "0x" + keccak(hb(code)).hex() == acc["codeHash"]
        if addr == ARBOS:
            vals = {}
            for (name, slot), spj in zip(SLOTS.items(), p["storageProof"]):
                vals[name] = verify_storage(acc["storageRoot"], slot, spj)
            out["arbosState"] = {k: (v if v < 2**64 else "0x%040x" % v) for k, v in vals.items()}
    out["accounts"] = accts
    save(f"state_{cid}.json", out)
    print(json.dumps(out["block"], indent=1)); print(json.dumps(out["arbosState"], indent=1))
    for k, v in accts.items(): print(k, v["label"], "|", "absent" if not v["exists"] else (v["code"], v.get("codeLen", ""), v["balanceWei"], "nonce", v["nonce"]))
main(int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else None)
