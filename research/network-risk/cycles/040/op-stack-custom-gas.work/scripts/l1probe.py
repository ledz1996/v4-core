"""Read the dispute path of an OP Stack chain on Ethereum from the portal down, on two providers, at one block.
Usage: l1probe.py <name> <portal> <out.json>"""
import sys, json; sys.path.insert(0, "scripts")
from lib import *
E = ["https://ethereum-rpc.publicnode.com", "https://rpc.mevblocker.io"]
name, portal, outp = sys.argv[1], sys.argv[2], sys.argv[3]
sel = lambda s: h(keccak(s.encode())[:4])
head = rpc(E[0], "eth_getBlockByNumber", ["finalized", False]); n = head["number"]
h2 = rpc(E[1], "eth_getBlockByNumber", [n, False])
out = {"chain": name, "l1Block": q(n), "l1Hash": head["hash"], "providers": [{"rpc": e, "client": rpc(e, "web3_clientVersion", [])} for e in E],
       "sameHash": h2["hash"] == head["hash"], "headerHashRecomputed": h(header_hash(head)) == head["hash"], "contracts": {}}
def call(to, sig, args=""):
    r = []
    for e in E:
        try: r.append(rpc(e, "eth_call", [{"to": to, "data": sel(sig) + args}, n], tries=2))
        except Exception as ex: r.append("ERR " + str(ex)[:80])
    return r
def addr(x): return "0x" + x[-40:]
def probe(label, to, sigs, args=""):
    d = out["contracts"].setdefault(label, {"address": to})
    code = [rpc(e, "eth_getCode", [to, n]) for e in E]
    d["codeLen"] = len(hx(code[0])); d["codeKeccak"] = h(keccak(hx(code[0]))); d["codeSameOnBoth"] = code[0] == code[1]
    d["impl1967"] = addr(rpc(E[0], "eth_getStorageAt", [to, "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc", n]))
    d["admin1967"] = addr(rpc(E[0], "eth_getStorageAt", [to, "0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103", n]))
    for s in sigs:
        r = call(to, s, args if "(" in s and not s.endswith("()") else "")
        d[s] = {"value": r[0], "same": r[0] == r[1]} if not r[0].startswith("ERR") else {"value": None, "err": r[0][:60], "same": r[1].startswith("ERR")}
    return d
P = probe("portal", portal, ["version()", "respectedGameType()", "disputeGameFactory()", "systemConfig()", "anchorStateRegistry()", "guardian()", "paused()",
     "proofMaturityDelaySeconds()", "disputeGameFinalityDelaySeconds()", "respectedGameTypeUpdatedAt()", "superchainConfig()", "ethLockbox()", "l2Oracle()", "proxyAdminOwner()", "proxyAdmin()"])
json.dump(out, open(outp, "w"), indent=1)
def val(d, k): return d.get(k, {}).get("value")
sc = val(P, "systemConfig()"); dgf = val(P, "disputeGameFactory()"); asr = val(P, "anchorStateRegistry()")
if sc: probe("systemConfig", addr(sc), ["version()", "l2ChainId()", "owner()", "batcherHash()", "unsafeBlockSigner()", "isCustomGasToken()", "gasPayingToken()", "gasPayingTokenName()", "gasPayingTokenSymbol()", "batchInbox()", "disputeGameFactory()", "optimismPortal()", "superchainConfig()", "guardian()", "paused()", "proxyAdminOwner()", "gasLimit()", "eip1559Denominator()", "eip1559Elasticity()", "operatorFeeScalar()", "operatorFeeConstant()", "isFeatureEnabled(bytes32)"])
gt = val(P, "respectedGameType()")
if asr:
    A = probe("anchorStateRegistry", addr(asr), ["version()", "respectedGameType()", "anchorGame()", "getAnchorRoot()", "disputeGameFactory()", "portal()", "systemConfig()", "superchainConfig()", "retirementTimestamp()", "disputeGameFinalityDelaySeconds()", "paused()", "proxyAdminOwner()"])
    if not gt: gt = val(A, "respectedGameType()")
    if not dgf: dgf = val(A, "disputeGameFactory()")
out["respectedGameType"] = q(gt) if gt else None
if dgf:
    D = probe("disputeGameFactory", addr(dgf), ["version()", "owner()", "gameCount()", "proxyAdminOwner()"])
    D["gameImpls"] = {}; D["initBonds"] = {}
    for t in sorted({0, 1, 2, 3, 4, 5, 6, 7, 8, 42, 254, 255, 1337, 6, q(gt) if gt else 0}):
        a = t.to_bytes(32, "big").hex()
        r = call(addr(dgf), "gameImpls(uint32)", a)
        if not r[0].startswith("ERR") and int(r[0], 16):
            D["gameImpls"][str(t)] = {"impl": addr(r[0]), "same": r[0] == r[1]}
            D["initBonds"][str(t)] = call(addr(dgf), "initBonds(uint32)", a)[0]
            r2 = call(addr(dgf), "gameArgs(uint32)", a)
            D.setdefault("gameArgs", {})[str(t)] = r2[0]
    GSIG = ["version()", "gameType()", "absolutePrestate()", "vm()", "maxGameDepth()", "splitDepth()", "maxClockDuration()", "clockExtension()", "weth()", "anchorStateRegistry()", "l2ChainId()",
            "proposer()", "challenger()", "sp1Verifier()", "SP1_VERIFIER()", "rollupConfigHash()", "ROLLUP_CONFIG_HASH()", "aggregationVkey()", "AGGREGATION_VKEY()", "rangeVkeyCommitment()", "RANGE_VKEY_COMMITMENT()",
            "challengerBond()", "CHALLENGER_BOND()", "maxChallengeDuration()", "MAX_CHALLENGE_DURATION()", "maxProveDuration()", "MAX_PROVE_DURATION()", "disputeGameFactory()", "DISPUTE_GAME_FACTORY()", "accessManager()", "ACCESS_MANAGER()",
            "teeProofVerifier()", "TEE_PROOF_VERIFIER()", "zkVerifier()", "ZK_VERIFIER()", "imageHash()", "TEE_IMAGE_HASH()", "ZK_IMAGE_HASH()", "CONFIG_HASH()", "configHash()", "BLOCK_INTERVAL()", "INTERMEDIATE_BLOCK_INTERVAL()", "PROOF_THRESHOLD()", "delayedWETH()", "DELAYED_WETH()", "owner()"]
    for t, g in D["gameImpls"].items():
        probe("gameImpl_" + t, g["impl"], GSIG)
json.dump(out, open(outp, "w"), indent=1)
for k, d in out["contracts"].items():
    print("==", k, d["address"], d["codeLen"], "impl", d["impl1967"], "admin", d["admin1967"])
    for s, v in d.items():
        if isinstance(v, dict) and "value" in v and v["value"] is not None: print("   ", s, v["value"][:200], "" if v["same"] else "DIFF")
        elif s in ("gameImpls", "initBonds", "gameArgs"): print("   ", s, json.dumps(v)[:600])
print(out["l1Block"], out["sameHash"], out["headerHashRecomputed"], out["providers"])
