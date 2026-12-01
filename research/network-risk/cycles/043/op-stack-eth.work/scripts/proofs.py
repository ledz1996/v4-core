"""Account and storage proofs at the L2 block whose output root is claimed on Ethereum (raw/anchor_<chain>_<n>.json).
Walks every proof from the header's state root with this unit's own trie code and compares the proven code hash with
the code fetched by state_scan.py.
usage: python3 -I scripts/proofs.py <chainId> <endpoint-index> [anchor-offset]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
cid = int(sys.argv[1]); c = CHAINS[cid]; url = c["rpc"][int(sys.argv[2])]; off = int(sys.argv[3]) if len(sys.argv) > 3 else 0
an = load(f"anchor_{cid}_{off}.json"); sc = load(f"state_scan_{cid}.json")
assert an["matches"]
blk = hex(an["l2Block"]); root = h2b(an["stateRoot"])
hdr = rpc(url, "eth_getBlockByNumber", [blk, False])
assert hdr["hash"] == an["l2Hash"] and b2h(header_hash(hdr)) == hdr["hash"] and hdr["stateRoot"] == an["stateRoot"]
IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
S = {}
for i in list(range(0, 0x12)) + [0x100]: S["0x" + i.to_bytes(20, "big").hex()] = "precompile range"
S["0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000"] = "LegacyERC20ETH address"
S["0xfffffffffffffffffffffffffffffffffffffffe"] = "system caller"
for i in (0x06, 0x22, 0x23, 0x24, 0x25, 0x29, 0x2a, 0x42): S["0x42000000000000000000000000000000000000" + "%02x" % i] = "predeploy"
if cid == 8453:
    for a in ["0x8453000000000000000000000000000000000001", "0x8453000000000000000000000000000000000002",
              "0xb20f000000000000000000000000000000000000", "0x813000000000000000000000000000000000aa02"]: S[a] = "Base native precompile address"
std = None
from collections import Counter
cnt = Counter(v["codeHash"] for a, v in sc["info"].items() if a.startswith("0x42000000000000000000000000000000000"))
std = cnt.most_common(1)[0][0]
for a, v in sc["info"].items():
    if v.get("implementation") or v["codeHash"] != std: S.setdefault(a, v["why"])
rows, bad = [], []
for a, why in S.items():
    time.sleep(0.6 if "drpc" in url else 0.25)
    want_impl = sc["info"].get(a, {}).get("implementation")
    p = rpc(url, "eth_getProof", [a, [IMPL] if want_impl else [], blk], retries=5)
    acc = verify_account(root, a, p)
    row = {"address": a, "why": why, "exists": acc["exists"], "balanceWei": str(acc["balance"]), "nonce": acc["nonce"], "codeHash": acc["codeHash"],
           "hasCode": acc["codeHash"] != b2h(EMPTY_CODE), "scanCodeHash": sc["info"].get(a, {}).get("codeHash")}
    row["codeMatchesScan"] = (row["scanCodeHash"] == acc["codeHash"]) if row["scanCodeHash"] else (not row["hasCode"])
    if want_impl:
        v = verify_storage(h2b(acc["storageRoot"]), h2b(IMPL), p["storageProof"][0]["proof"])
        row["implementationProven"] = "0x" + v.to_bytes(32, "big")[-20:].hex(); row["implementationMatchesScan"] = row["implementationProven"] == want_impl
        if not row["implementationMatchesScan"]: bad.append(row)
    if not row["codeMatchesScan"]: bad.append(row)
    rows.append(row)
out = {"chainId": cid, "url": url, "block": an["l2Block"], "blockHash": an["l2Hash"], "stateRoot": an["stateRoot"],
       "l1Claim": an["game"]["rootClaim"], "l1Game": an["game"]["proxy"], "l1GameStatus": an["game"]["status"], "claimKind": an.get("matchedAs", [an["kind"]]),
       "proofs": len(rows), "mismatches": bad, "rows": rows}
save(f"proofs_{cid}.json", out)
print(cid, "block", an["l2Block"], "proofs", len(rows), "mismatches", len(bad))
print("  no code proven at:", [r["address"][-6:] for r in rows if not r["hasCode"]])
pmr = [r for r in rows if r["address"] == c["pm"]][0]
print("  PoolManager balance wei", pmr["balanceWei"], "codeHash", pmr["codeHash"])
for r in bad: print("  MISMATCH", r)
