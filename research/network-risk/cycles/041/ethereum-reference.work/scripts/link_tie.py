"""Link two signed execution blocks and the trusted beacon roots through system contract words proven under the
later signed state root.

  link_tie.py <work dir> <earlier lc json> <later lc json> <out json> <proof rpc>

1. EIP-2935: the word for the earlier signed block number, proven under the later signed state root, must equal the
   earlier signed block hash (the earlier finalized block is an ancestor of the later one).
2. EIP-4788: for each beacon root this review trusted from the Checkpointz operators (T0, T1) and for the earlier
   finalized beacon root, the ring word written by the next block must equal that root.
"""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import rpcu
from exec_tie import prove_account, prove_slot, slot_hex, hx, HISTORY, BEACON_ROOTS, RING
work, ap, bp, outp, rpc = sys.argv[1:6]
A, Bj = json.load(open(ap)), json.load(open(bp)); a, b = A["signed"], Bj["signed"]
N = b["executionBlockNumber"]; root = hx(b["executionStateRoot"]); GENESIS_TIME = 1606824023
out = {"earlier": a["executionBlockNumber"], "later": N, "checks": [], "ok": True, "endpoint": {rpc: rpcu.call(rpc, "web3_clientVersion", [])}}
def check(name, ok, **kw):
    out["checks"].append({"check": name, "ok": bool(ok), **kw}); out["ok"] &= bool(ok); print(("ok   " if ok else "FAIL ") + name + " " + json.dumps(kw)[:300])
n0 = a["executionBlockNumber"]
pr = rpcu.call(rpc, "eth_getProof", [HISTORY, [slot_hex(n0 % RING)], hex(N)]); json.dump(pr, open(os.path.join(work, f"raw/proof-2935-link-{n0}-{N}.json"), "w"))
acct = prove_account(root, HISTORY, pr); v = slot_hex(prove_slot(acct["storageRoot"], slot_hex(n0 % RING), pr["storageProof"][0]))
check("earlier signed block hash is the EIP-2935 word under the later signed state root", v == a["executionBlockHash"] and 0 < N - n0 <= RING, proven=v, distance=N - n0)
roots = {"T0": (A["trustedRoots"]["T0"]["slot"], A["trustedRoots"]["T0"]["root"]), "T1": (A["trustedRoots"]["T1"]["slot"], A["trustedRoots"]["T1"]["root"]),
         "earlier finalized beacon root": (a["slot"], a["beaconRoot"])}
for name, (slot, want) in roots.items():
    found = None
    for child in range(slot + 1, slot + 9):                      # the next block that was not missed carries the root
        ts = GENESIS_TIME + 12 * child
        pr = rpcu.call(rpc, "eth_getProof", [BEACON_ROOTS, [slot_hex(ts % RING), slot_hex(ts % RING + RING)], hex(N)])
        acct = prove_account(root, BEACON_ROOTS, pr)
        t = prove_slot(acct["storageRoot"], slot_hex(ts % RING), pr["storageProof"][0]); r = slot_hex(prove_slot(acct["storageRoot"], slot_hex(ts % RING + RING), pr["storageProof"][1]))
        if t == ts:
            json.dump(pr, open(os.path.join(work, f"raw/proof-4788-link-{slot}-{N}.json"), "w")); found = (child, r); break
    check(f"{name} (slot {slot}) is the EIP-4788 word of the next block, proven under the later signed state root", found is not None and found[1] == want,
          childSlot=found and found[0], proven=found and found[1], trusted=want)
json.dump(out, open(outp, "w"), indent=1); sys.exit(0 if out["ok"] else 1)
