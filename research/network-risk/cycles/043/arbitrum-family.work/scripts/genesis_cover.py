"""Enumerate the whole account trie of block 0 by proof. For a list of candidate addresses fetch account proofs at
block 0 and walk them from the state root of the block 0 header (hash recomputed). Then check that every non-empty
child of every branch node on those paths leads to one of the proven accounts. If so the candidates are all accounts
of the genesis state. Output raw/genesis_cover_<chainId>.json. Run: python3 -I scripts/genesis_cover.py <chainId>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
from lib import _nibbles, _hp
def a(n): return "0x%040x" % n
def main(cid, extra):
    u = EP[cid][0]; h = rpc(u, "eth_getBlockByNumber", ["0x0", False]); assert header_hash(h) == h["hash"]
    cands = [a(i) for i in range(1, 0x12)] + [a(0x100)] + [a(i) for i in range(0x64, 0x75)] + [a(0xff), a(0xc8), a(0xc9), a(0xa4b05), a(0),
             "0xa4b05fffffffffffffffffffffffffffffffffff", "0xa4b0500000000000000000000000000000000001", "0xa4b00000000000000000000000000000000000f6",
             "0x0000f90827f1c53a10cb7a02335b175320002935", "0x000f3df6d732807ef1319fb7b8bb8522d0beac02", PM[cid]] + extra
    branches = {}; accounts = {}; foreign = set()
    for ad in cands:
        p = rpc(u, "eth_getProof", [ad, [], "0x0"]); acc = verify_account(h["stateRoot"], ad, p)
        path = _nibbles(keccak(hb(ad))); i = 0
        for node in p["accountProof"]:
            d = rlp_dec(hb(node))
            if len(d) == 17:
                branches[tuple(path[:i])] = [k for k in range(16) if d[k] != b""]; i += 1
            else:
                pp, leaf = _hp(d[0])
                if path[i:i + len(pp)] != pp:  # a leaf or extension of some other key: record where it sits
                    foreign.add("".join("%x" % n for n in path[:i] + pp)); break
                i += len(pp)
        if acc is not None:
            kind = "empty" if acc["codeHash"] == EMPTY_CODE else ("0xfe" if acc["codeHash"] == FE_CODE else "other")
            accounts[ad] = {"path": "".join("%x" % n for n in path), "code": kind, "codeHash": acc["codeHash"], "balanceWei": str(acc["balance"]), "nonce": acc["nonce"]}
    paths = [v["path"] for v in accounts.values()]; unexplained = []
    for f in sorted(foreign):  # a leaf or extension met on the way to an absent candidate must belong to a proven account
        if not any(x.startswith(f) for x in paths): unexplained.append({"foreignNodePath": f})
    for pre, kids in branches.items():
        ps = "".join("%x" % n for n in pre)
        for k in kids:
            if not any(x.startswith(ps + "%x" % k) for x in paths): unexplained.append({"branchAt": ps, "child": "%x" % k})
    out = {"chainId": cid, "block0": {"hash": h["hash"], "stateRoot": h["stateRoot"], "mixHash": h["mixHash"], "hashRecomputed": True},
           "candidates": len(cands), "accountsProven": accounts, "branchNodes": len(branches), "unexplainedChildren": unexplained,
           "allAccountsEnumerated": not unexplained}
    save(f"genesis_cover_{cid}.json", out)
    print(json.dumps({k: v for k, v in out.items() if k != "accountsProven"}, indent=1))
    for k, v in accounts.items(): print(k, v["code"], v["balanceWei"], v["nonce"])
main(int(sys.argv[1]), [x.lower() for x in sys.argv[2:]])
