"""Read, at one finalized Ethereum block and from two providers, which contract and program judges each chain's state.
Usage: l1probe.py <out.json>"""
import sys, json; sys.path.insert(0, "scripts")
from lib import *
E = ["https://ethereum-rpc.publicnode.com", "https://rpc.mevblocker.io"]
PORTAL = {10: "0xbEb5Fc579115071764c7423A4f12eDde41f106Ed", 8453: "0x49048044D57e1C92A77f79988d21Fa8fAF74E97e", 130: "0x0bd48f6B86a26D3a217d0Fa6FfE2B491B956A7a2",
          7777777: "0x1a0ad011913A150f69f6A19DF447A0CfD9551054", 480: "0xd5ec14a83B7d95BE1E2Ac12523e2dEE12Cbeea6C", 57073: "0x5d66C1782664115999C47c9fA5cd031f495D3e4F",
          1868: "0x88e529A6ccd302c948689Cd5156C83D4614FAE92"}
sel = lambda s: h(keccak(s.encode())[:4])
F = rpc(E[0], "eth_getBlockByNumber", ["finalized", False]); n1 = F["number"]
F2 = rpc(E[1], "eth_getBlockByNumber", [n1, False])
out = {"l1Block": q(n1), "l1Hash": F["hash"], "l1HashRecomputed": h(header_hash(F)) == F["hash"], "secondProviderSameHash": F2["hash"] == F["hash"],
       "providers": [{"rpc": e, "client": rpc(e, "web3_clientVersion", [])} for e in E], "chains": {}}
disagree = []
def call(to, sig, args=""):
    data = sel(sig) + args; res = []
    for e in E:
        try: res.append(rpc(e, "eth_call", [{"to": to, "data": data}, n1], tries=3))
        except Exception as ex: res.append("REVERT")
    if res[0] != res[1]: disagree.append([to, sig, args, res])
    return res[0]
def addr(w): return None if w in (None, "REVERT") or len(w) < 66 else "0x" + w[-40:]
def u(w): return None if w in (None, "REVERT", "0x") else int(w, 16)
def pad(n): return format(n, "064x")
for cid, portal in PORTAL.items():
    c = {"portal": portal}
    c["portalVersion"] = call(portal, "version()")
    c["portalRespectedGameType"] = u(call(portal, "respectedGameType()"))
    c["dgf"] = addr(call(portal, "disputeGameFactory()")); c["asr"] = addr(call(portal, "anchorStateRegistry()"))
    c["systemConfig"] = addr(call(portal, "systemConfig()")); c["proofMaturityDelaySeconds"] = u(call(portal, "proofMaturityDelaySeconds()"))
    c["guardian"] = addr(call(portal, "guardian()")); c["paused"] = u(call(portal, "paused()"))
    a = c["asr"]
    if a:
        c["asrVersion"] = call(a, "version()"); c["asrRespectedGameType"] = u(call(a, "respectedGameType()"))
        c["anchorRoot"] = call(a, "getAnchorRoot()"); c["anchorGame"] = addr(call(a, "anchorGame()"))
        c["finalityDelay"] = u(call(a, "disputeGameFinalityDelaySeconds()")); c["retirementTimestamp"] = u(call(a, "retirementTimestamp()"))
    d = c["dgf"]; t = c.get("asrRespectedGameType") if c.get("asrRespectedGameType") is not None else c["portalRespectedGameType"]
    c["respected"] = t
    if d and t is not None:
        c["dgfVersion"] = call(d, "version()"); c["gameCount"] = u(call(d, "gameCount()")); c["dgfOwner"] = addr(call(d, "owner()"))
        c["impls"] = {}
        for gt in sorted(set([0, 1, 4, 5, 8, 9, 42, 621, t])):
            im = addr(call(d, "gameImpls(uint32)", pad(gt)))
            if not im or int(im, 16) == 0: continue
            g = {"impl": im, "initBond": u(call(d, "initBonds(uint32)", pad(gt))), "gameArgs": call(d, "gameArgs(uint32)", pad(gt))}
            g["implCodeLen"] = (len(rpc(E[0], "eth_getCode", [im, n1])) - 2) // 2
            for s in ("version()", "absolutePrestate()", "vm()", "maxClockDuration()", "clockExtension()", "maxGameDepth()", "splitDepth()", "proposer()", "challenger()",
                      "l2ChainId()", "anchorStateRegistry()", "weth()", "gameType()", "PROOF_THRESHOLD()", "TEE_IMAGE_HASH()", "ZK_RANGE_HASH()", "ZK_AGGREGATE_HASH()",
                      "TEE_VERIFIER()", "ZK_VERIFIER()", "BLOCK_INTERVAL()", "INTERMEDIATE_BLOCK_INTERVAL()", "SLOW_FINALIZATION_DELAY()", "FAST_FINALIZATION_DELAY()"):
                r = call(im, s)
                if r != "REVERT": g[s] = r
            c["impls"][gt] = g
    out["chains"][cid] = c
    print(cid, json.dumps({k: v for k, v in c.items() if k != "impls"}))
    for gt, g in c.get("impls", {}).items(): print("   type", gt, json.dumps(g)[:1500])
out["providerDisagreements"] = disagree
json.dump(out, open(sys.argv[1], "w"), indent=1)
print("disagreements", len(disagree))
