"""The verifier's proof walker against the review's shared one (tools/opdiff/anchor.py) on saved proofs, and
tampered proofs against the verifier's walker. Seed 40. Writes out/walker_check.json."""
import sys, os, json, glob, random
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools", "opdiff"))
import anchor
from vlib import mpt_get, hx, rlp_dec, ProofError, keccak
rnd = random.Random(40)
res = dict(proofsCompared=0, walkersAgree=0, tampered=0, tamperedRejected=0, tamperedAcceptedSameValue=0, tamperedAcceptedOtherValue=0, valueSwapped=0, valueSwappedRejected=0)
dirs = sorted(glob.glob(os.path.join(HERE, "raw", "*", "*")))
rnd.shuffle(dirs)
for d in dirs[:40]:
    if not os.path.exists(os.path.join(d, "proof_post.json")): continue
    pr = json.load(open(os.path.join(d, "proof_post.json"))); hd = json.load(open(os.path.join(d, "header_post.json")))
    root = hx(hd["stateRoot"]); addr = hx(pr.get("address") or ("0x" + os.path.basename(os.path.dirname(d))))  # address field is in the node answer
    acct = mpt_get(root, addr, [hx(x) for x in pr["accountProof"]]) if pr.get("address") else None
    if acct is None: continue
    sroot = rlp_dec(acct)[0][2]
    for ent in pr["storageProof"]:
        k = hx(ent["key"]).rjust(32, b"\0"); p = [hx(x) for x in ent["proof"]]
        mine = mpt_get(sroot, k, p) or b""
        theirs = anchor.verify_proof(sroot, k, p)
        res["proofsCompared"] += 1; res["walkersAgree"] += 1 if mine == theirs else 0
        if not p: continue
        # fault 1: one flipped bit in one node
        q = [bytearray(x) for x in p]; i = rnd.randrange(len(q)); j = rnd.randrange(len(q[i])); q[i][j] ^= 1 << rnd.randrange(8)
        res["tampered"] += 1
        try:
            got = mpt_get(sroot, k, [bytes(x) for x in q]) or b""
            if got == mine: res["tamperedAcceptedSameValue"] += 1
            else: res["tamperedAcceptedOtherValue"] += 1
        except (ProofError, ValueError, IndexError): res["tamperedRejected"] += 1
        # fault 2: the proof of another slot offered for this slot (a node that answers with a real but wrong path)
        other = rnd.choice(pr["storageProof"])
        if other["key"] != ent["key"] and other["proof"]:
            res["valueSwapped"] += 1
            try:
                got = mpt_get(sroot, k, [hx(x) for x in other["proof"]]) or b""
                res["valueSwappedRejected"] += 1 if got != (mpt_get(sroot, hx(other["key"]).rjust(32, b"\0"), [hx(x) for x in other["proof"]]) or b"") or got == mine else 0
            except (ProofError, ValueError, IndexError): res["valueSwappedRejected"] += 1
print(json.dumps(res)); json.dump(res, open(os.path.join(HERE, "out", "walker_check.json"), "w"), indent=1)
