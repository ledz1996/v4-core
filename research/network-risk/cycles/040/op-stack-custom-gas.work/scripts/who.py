"""Who holds each role in the dispute path: code size, Safe owners and threshold, owner(), and the OP Succinct
access manager and verifier gateway settings. Read on two Ethereum providers at one finalized block.
Usage: who.py <out.json>"""
import sys, json; sys.path.insert(0, "scripts")
from lib import *
E = ["https://ethereum-rpc.publicnode.com", "https://rpc.mevblocker.io"]
sel = lambda s: h(keccak(s.encode())[:4])
L1 = rpc(E[0], "eth_getBlockByNumber", ["finalized", False]); n1 = L1["number"]
def call(to, sig, args="", both=True):
    try: a = rpc(E[0], "eth_call", [{"to": to, "data": sel(sig) + args}, n1], tries=2)
    except Exception as e: return None
    if both:
        try: b = rpc(E[1], "eth_call", [{"to": to, "data": sel(sig) + args}, n1], tries=3)
        except Exception as e: b = None
        if b != a: return {"value": a, "secondProvider": b}
    return a
def A(x): return "0x" + x[-40:] if isinstance(x, str) and len(x) >= 42 else x
def who(a):
    code = hx(rpc(E[0], "eth_getCode", [a, n1])); r = {"address": a, "codeLen": len(code)}
    if code[:3] == bytes.fromhex("ef0100"): r["delegation7702"] = "0x" + code[3:].hex()
    if not code: r["nonce"] = q(rpc(E[0], "eth_getTransactionCount", [a, n1])); return r
    th = call(a, "getThreshold()")
    if isinstance(th, str) and len(th) == 66:
        ow = call(a, "getOwners()")
        if isinstance(ow, str) and len(ow) > 130:
            b = hx(ow); k = int.from_bytes(b[32:64], "big"); r["safe"] = {"threshold": q(th), "owners": ["0x" + b[64 + 32 * i + 12:96 + 32 * i].hex() for i in range(k)]}
            v = call(a, "VERSION()")
            return r
    o = call(a, "owner()")
    if isinstance(o, str) and len(o) == 66: r["owner"] = A(o)
    r["impl1967"] = A(rpc(E[0], "eth_getStorageAt", [a, "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc", n1]))
    r["admin1967"] = A(rpc(E[0], "eth_getStorageAt", [a, "0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103", n1]))
    return r
def deep(a, depth=0, seen=None):
    seen = seen if seen is not None else {}
    a = a.lower()
    if a in seen or depth > 3 or int(a, 16) == 0: return seen
    r = who(a); seen[a] = r
    for nxt in [r.get("owner"), r.get("admin1967")] + (r.get("safe", {}).get("owners", []) if depth < 2 else []):
        if nxt and int(nxt, 16): deep(nxt, depth + 1, seen)
    return seen
CH = {"celo": {"guardian": "0x9eb44da23433b5caa1c87e35594d15fceb08d34d", "proxyAdminOwner": "0x4092a77baf58fef0309452ceacb09221e556e112", "dgf": "0xfbac162162f4009bb007c6debc36b1dac10af683", "accessManager": "0x2c4e8f333224139193790fb27fc99b926061d889",
               "sp1Verifier": "0x3b6041173b80e77f038f3f2c0f9744f04837185e", "proposer1": "0x1204884e697efd929729b9a717ea14496298a689", "challenger1": "0x6b145ebf66602ec524b196426b46631259689583", "superchainConfig": "0x25035d2233d099f0ba710ca1e5a3834842870c66", "game42": "0x1736c1014bdca32abe1bd67762ba97673701ede7"},
      "xlayer": {"guardian": "0x6ee7bda7af04f61ccf93ab4b8db2289abe76c6aa", "proxyAdminOwner": "0xc290be56089bcc83c6993583ce2cf51a7951d45a", "dgf": "0x9d4c8faeaddddeee1ed0c92dabad815c2484f675", "dgfOwner": "0xfa3a5834d9990b94045c7b3229547ff101d552d6", "accessManager": "0x98ba64d8c8dd33bd75f2154214bfd849d0d5c17b",
                 "sp1Verifier": "0x397a5f7f3dbd538f23de225b51f532c34448da9b", "proposer1": "0xe43944421681170648e10007f73816e04f74394f", "challenger1": "0x736e68af2cbf2ab0e46e4310fe5ae568b3642ff6", "creator1961": "0x107ade6620bdf3b701f0ae2f110ea5ec5c7410a3", "superchainConfig": "0x6a95d7aac3d41761426761af031c5034b7b347d4", "game42": "0x8841fa06099fedfe7db6962926c6a281e9e1e607"}}
out = {"l1Block": q(n1), "l1Hash": L1["hash"], "providers": [{"rpc": e, "client": rpc(e, "web3_clientVersion", [])} for e in E], "chains": {}}
P = lambda a: "0" * 24 + a[2:]
for name, c in CH.items():
    o = out["chains"][name] = {"roles": {}, "accounts": {}}
    for role, a in c.items():
        o["roles"][role] = a; deep(a, 0, o["accounts"])
    am = c["accessManager"]; m = o["accessManager"] = {}
    for s in ("owner()", "FALLBACK_TIMEOUT()", "getLastProposalTimestamp()", "isProposalPermissionlessMode()", "DISPUTE_GAME_FACTORY()", "DEPLOYMENT_TIMESTAMP()"):
        m[s] = call(am, s)
    for who_, label in ((c["proposer1"], "proposer1"), (c["challenger1"], "challenger1"), ("0x" + "0" * 40, "zero"), ("0x" + "1" * 40, "arbitrary"), (c.get("creator1961", "0x" + "2" * 40), "creator1961")):
        for s in ("isAllowedProposer(address)", "isAllowedChallenger(address)", "proposers(address)", "challengers(address)"):
            m[f"{s}:{label}"] = call(am, s, P(who_))
    v = c["sp1Verifier"]; g = o["sp1Verifier"] = {}
    for s in ("owner()", "VERSION()", "VERIFIER_HASH()"): g[s] = call(v, s)
    d = o["factory"] = {}
    for s in ("owner()", "gameCount()", "version()"): d[s] = call(c["dgf"], s)
    for t in (0, 1, 42, 1961, 6, 254, 255, 1960, 196, 1952, 2000, 100, 1337, 4242):
        r = call(c["dgf"], "gameImpls(uint32)", t.to_bytes(32, "big").hex())
        if isinstance(r, str) and int(r, 16): d[f"gameImpls({t})"] = A(r); d[f"initBonds({t})"] = call(c["dgf"], "initBonds(uint32)", t.to_bytes(32, "big").hex())
    sc = o["superchainConfig"] = {}
    for s in ("guardian()", "paused()", "version()", "pauseExpiry()"): sc[s] = call(c["superchainConfig"], s) if s != "paused()" else call(c["superchainConfig"], "paused()")
    json.dump(out, open(sys.argv[1], "w"), indent=1)
for name, o in out["chains"].items():
    print("=====", name)
    for a, r in o["accounts"].items():
        role = [k for k, v in o["roles"].items() if v.lower() == a]
        print(" ", a, role, {k: v for k, v in r.items() if k != "address"})
    for k in ("accessManager", "sp1Verifier", "factory", "superchainConfig"): print(" ", k, json.dumps(o[k]))
