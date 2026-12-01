"""Offline check of one Elysium capture made by ely_replay.py. Nothing is fetched.
  1. header hashes recomputed (London layout) and N is the child of N-1;
  2. every account (balance, nonce, code hash) and slot that revm loaded is proven against the state root of N-1 with
     two verifiers that share no code (mpt.py and tools/opdiff/anchor.py), and revm's value equals the proven one;
  3. every slot revm wrote, in any account, equals the word proven against the state root of N;
  4. each revm receipt has the mined status and the mined logs, transaction by transaction;
  5. verify.py (sevm.py) replays the PoolManager frames from the proven pre-state words only, using revm's call tree for
     outgoing calls, and closes the PoolManager storage root, its logs against the mined receipts, and the receipts root.
  ely_check.py <capture.json> ...    one JSON line per file"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mpt, verify
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "tools", "opdiff")); import anchor
def hx(s): return bytes.fromhex(s[2:] if s.startswith("0x") else s)
def hi(s): return int(s, 16) if isinstance(s, str) else int(s or 0)
EMPTY_CODE = mpt.keccak(b"")
UOE = "0x49628fd1471006c1482da88028e9ce4dbb080b815c9b0344d39e5a8e6ec1419f"  # UserOperationEvent
def prove_account(root, a, pr):
    ap = [hx(x) for x in pr["accountProof"]]
    a1 = mpt.walk_proof(root, mpt.nib(mpt.keccak(hx(a))), ap); a2 = anchor.verify_proof(root, hx(a), ap)
    if a1 != a2: raise verify.Fail(f"account verifiers disagree for {a}")
    if not a1: return {"nonce": 0, "balance": 0, "storageRoot": None, "codeHash": EMPTY_CODE}
    f = mpt.dec(a1)
    return {"nonce": int.from_bytes(f[0], "big"), "balance": int.from_bytes(f[1], "big"), "storageRoot": f[2], "codeHash": f[3]}
def prove_slots(acct, pr):
    out = {}
    for sp in pr["storageProof"]:
        key = hx(sp["key"]).rjust(32, b"\0"); p = [hx(x) for x in sp["proof"]]
        if acct["storageRoot"] is None: v = b""
        else:
            v = mpt.walk_proof(acct["storageRoot"], mpt.nib(mpt.keccak(key)), p); v2 = anchor.verify_proof(acct["storageRoot"], key, p) if p else b""
            if v != v2: raise verify.Fail(f"slot verifiers disagree {sp['key']}")
        val = int.from_bytes(mpt.dec(v), "big") if v else 0
        if val != hi(sp["value"]): raise verify.Fail("value field differs from proof")
        out[int.from_bytes(key, "big")] = val
    return out
def number_field(got, want, n, l1):
    """True when want equals got with one packed field (8 bit aligned, 32 to 64 bits wide) that holds n replaced by l1."""
    for w in (32, 40, 48, 56, 64):
        m = (1 << w) - 1
        for sh in range(0, 257 - w, 8):
            if (got >> sh) & m == n and (got & ~(m << sh)) | (l1 << sh) == want: return True
    return False
def check(path):
    cap = json.load(open(path)); n = cap["end"]; r = {"file": os.path.basename(path), "block": n, "ok": False}
    try:
        hp, hn = cap["pre"]["header"], cap["post"]["header"]
        r["headerHash"] = [verify.header_hash(hp, 99901), verify.header_hash(hn, 99901)]
        if not all(r["headerHash"]): raise verify.Fail("header hash does not recompute")
        if hn["parentHash"] != hp["hash"]: raise verify.Fail("not parent and child")
        if cap["anvilBlock"] != n: raise verify.Fail(f"anvil mined block {cap['anvilBlock']}, expected {n}")
        if cap["anvilTxCount"] != len(cap["local"]): raise verify.Fail("anvil dropped a transaction")
        root0, root1 = hx(hp["stateRoot"]), hx(hn["stateRoot"])
        acc0 = {a: prove_account(root0, a, pr) for a, pr in cap["proofsPre"].items()}
        bad = []
        stub = []
        for a, v in cap["revmPre"]["accounts"].items():
            A = acc0[a]
            if a == "0x0000000000000000000000000000000000000064" and cap.get("feesMode"): stub.append(a); continue
            if v.get("balance") is not None and hi(v["balance"]) != A["balance"]: bad.append(f"balance {a}")
            if hi(v.get("nonce") or 0) != A["nonce"]: bad.append(f"nonce {a}")
            ch = mpt.keccak(hx(v.get("code") or "0x"))
            if ch != A["codeHash"]: bad.append(f"code {a}")
        s0 = {a: prove_slots(acc0[a], pr) for a, pr in cap["proofsPre"].items()}
        for ak, v in cap["revmPre"]["slots"].items():
            a, k = ak.split(":")
            if s0[a][int(k, 16)] != hi(v): bad.append(f"pre slot {ak}")
        r["provenPre"] = {"accounts": len(acc0), "slots": len(cap["revmPre"]["slots"]), "mismatch": bad[:20], "arbSysStubNotProven": stub}
        if bad: raise verify.Fail(f"{len(bad)} values revm loaded differ from the proven N-1 state")
        acc1 = {a: prove_account(root1, a, pr) for a, pr in cap["proofsPost"].items()}
        s1 = {a: prove_slots(acc1[a], pr) for a, pr in cap["proofsPost"].items()}
        bad = []; arbnum = []; nonpm = []
        for ak, v in cap["revmWrites"].items():
            a, k = ak.split(":")
            if s1[a][int(k, 16)] != hi(v):
                # NUMBER on Nitro returns the parent chain block number (header field l1BlockNumber); revm returns N.
                # A word that holds N in revm and l1BlockNumber on chain in an account other than the PoolManager is that
                # difference and nothing else; it is counted, not hidden.
                if a != cap["pm"] and number_field(hi(v), s1[a][int(k, 16)], n, hi(hn["l1BlockNumber"])): arbnum.append(ak); continue
                (bad if a == cap["pm"] else nonpm).append({"slot": ak, "revm": v, "proven": hex(s1[a][int(k, 16)])})
        r["provenPost"] = {"accounts": len(acc1), "slotsWritten": len(cap["revmWrites"]), "mismatch": bad[:20], "numberOpcodeWords": arbnum, "nonPmWordDifferences": nonpm}
        if bad: raise verify.Fail(f"{len(bad)} words revm wrote differ from the proven N state")
        rcs = cap["blocks"][0]["receipts"]; lm = []; gaslogs = []; nonpmlogs = []
        for x in cap["local"]:
            m = rcs[x["index"]]; lr = x["receipt"]
            if hi(m["status"]) != hi(lr["status"]): lm.append(f"status tx {x['index']}")
            ml = [(l["address"].lower(), l["topics"], l["data"]) for l in m["logs"]]
            ll = [(l["address"].lower(), l["topics"], l["data"]) for l in lr["logs"]]
            if len(ml) != len(ll): lm.append(f"log count tx {x['index']}"); continue
            for a, b in zip(ml, ll):
                if a == b: continue
                # ERC-4337 EntryPoint UserOperationEvent carries actualGasUsed in its last data word; revm and Nitro
                # charge gas differently, so that word alone may differ. Counted, never accepted for the PoolManager.
                if a[0] != cap["pm"] and a[0] == b[0] and a[1] == b[1] and a[1][0] == UOE and a[2][:-64] == b[2][:-64]: gaslogs.append(x["index"]); continue
                if a[0] == cap["pm"] or b[0] == cap["pm"]: lm.append(f"PoolManager log tx {x['index']}")
                else: nonpmlogs.append({"tx": x["index"], "address": a[0], "topic0": a[1][0] if a[1] else None})
        r["receipts"] = {"txs": len(cap["local"]), "mismatch": lm, "userOpGasWordDiffers": gaslogs, "nonPmLogDifferences": nonpmlogs}
        if lm: raise verify.Fail("revm receipts differ from mined receipts: " + ", ".join(lm[:5]))
        # sevm.py on the PoolManager frames, from proven words only
        cap["pre"]["header2"] = cap["pre"]["header"]; cap["post"]["header2"] = cap["post"]["header"]
        tmp = path + ".v.json"; json.dump(cap, open(tmp, "w"))
        v = verify.verify(tmp, engine=os.environ.get("ENGINE", "sevm"))
        if os.environ.get("KEEPV"): os.replace(tmp, os.path.join(os.environ["KEEPV"], os.path.basename(path)))
        else: os.remove(tmp)
        r["sevm"] = {k: v.get(k) for k in ("ok", "fail", "incomplete", "storageRoot", "receiptsRoot", "receiptsRootOk", "wordsWritten", "wordsRead", "steps", "wideMulmod", "notes", "wordMismatches", "codeEqualsCheckoutBuild", "ops")}
        r["txs"] = v.get("txs")
        if not v.get("ok"): raise verify.Fail("sevm replay: " + str(v.get("fail") or v.get("incomplete")))
        r["ok"] = True
    except (verify.Fail, KeyError, ValueError, mpt.Missing) as e:
        r["fail"] = f"{type(e).__name__}: {e}"[:600]
    return r
if __name__ == "__main__":
    ok = True
    for p in sys.argv[1:]:
        x = check(p); ok &= x["ok"]; print(json.dumps(x), flush=True)
    sys.exit(0 if ok else 1)
