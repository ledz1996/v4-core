"""H2: are the Ethereum blocks at which cycle 40 read an Arbitrum One claim and an OP Stack (Celo) claim ancestors of
the execution block under the sync committee signature, and do the claim words prove against those blocks' state?

  h2_tie.py <work dir> <lc json> <out json> <header rpc> <proof rpc> [<second proof rpc>]

Method 1: parent hash walk. Every header's hash is recomputed from its RLP; the first must equal the signed block
hash and each next must equal the parentHash field of the one before.
Method 2: EIP-2935. The history contract's word for each target block number is proven by Merkle proof under the
signed state root. It shares the proof walk with nothing in method 1.
Cycle 40 files are used as the list of numbers, hashes and words to test against.
"""
import sys, os, json, hashlib, copy
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rpcu
from exec_tie import header_hash, HEADER_FIELDS, prove_account, prove_slot, slot_hex, hx, keccak, HISTORY, RING

C40 = os.path.abspath(os.path.join(HERE, "../../../040"))
ROLLUP = "0x4dceb440657f21083db8add07665f8ddbe1dcfc0"        # Arbitrum One rollup proxy, from cycle 40's file

def main():
    work, lcp, outp, hrpc, prpc = sys.argv[1:6]; prpc2 = sys.argv[6] if len(sys.argv) > 6 else None
    signed = json.load(open(lcp))["signed"]; N = signed["executionBlockNumber"]; root = hx(signed["executionStateRoot"])
    rawd = os.path.join(work, "raw"); out = {"signedBlock": N, "signedHash": signed["executionBlockHash"], "checks": [], "ok": True}
    def check(name, ok, **kw):
        out["checks"].append({"check": name, "ok": bool(ok), **kw}); out["ok"] &= bool(ok)
        print(("ok   " if ok else "FAIL ") + name + " " + json.dumps(kw)[:400], flush=True)
    out["endpoints"] = {u: {"before": rpcu.call(u, "web3_clientVersion", [])} for u in {hrpc, prpc} | ({prpc2} if prpc2 else set())}

    arb = json.load(open(os.path.join(C40, "arbitrum-family.work/raw/rollup-slots-42161.json")))
    celo = json.load(open(os.path.join(C40, "op-stack-custom-gas.work/out/l1tie-celo-inwindow.json")))
    game = celo["ties"][0]
    targets = {arb["block"]: arb["second"]["hash"], celo["l1Block"]: celo["l1Hash"]}
    out["cycle40"] = {"arbitrum": {"block": arb["block"], "hash": arb["second"]["hash"], "slot104": arb["nonzeroSlots"]["104"], "slot116": arb["nonzeroSlots"]["116"],
                                   "storageRoot": arb["account"]["storageRoot"], "codeHash": arb["account"]["codeHash"]},
                      "celo": {"block": celo["l1Block"], "hash": celo["l1Hash"], "game": game["game"]["proxy"], "rootClaim": game["rootClaim"],
                               "status": game["status"], "createdAt": game["createdAt()"], "resolvedAt": game["resolvedAt()"], "l2Block": game["l2BlockOfGame"]}}
    low = min(targets)

    # ---- method 1: the walk
    headers = {}
    hp = os.path.join(rawd, f"headers-{low}-{N}.json")
    if os.path.exists(hp): headers = {int(k): v for k, v in json.load(open(hp)).items()}
    need = [n for n in range(low, N + 1) if n not in headers]
    for i in range(0, len(need), 100):
        chunk = need[i:i + 100]
        for n, h in zip(chunk, rpcu.batch(hrpc, [("eth_getBlockByNumber", [hex(n), False]) for n in chunk])):
            headers[n] = {k: h[k] for k, _ in HEADER_FIELDS if k in h}
    json.dump({str(k): headers[k] for k in sorted(headers)}, open(hp, "w"))
    out["headersFile"] = {"path": os.path.relpath(hp, work), "sha256": hashlib.sha256(open(hp, "rb").read()).hexdigest(), "count": len(headers)}
    def walk(hd, top_hash):
        want = top_hash; reached = {}
        for n in range(N, low - 1, -1):
            h = hd[n]
            if int(h["number"], 16) != n: return n, reached
            if "0x" + header_hash(h).hex() != want: return n, reached
            reached[n] = want; want = h["parentHash"]
        return None, reached
    broke, reached = walk(headers, signed["executionBlockHash"])
    check("parent hash walk closes from the signed block down to the lowest target", broke is None, headersHashed=len(reached), brokeAt=broke)
    for n, hsh in sorted(targets.items()):
        check(f"block {n} reached by the walk has the hash cycle 40 recorded", reached.get(n) == hsh, walked=reached.get(n), cycle40=hsh, depthBelowSigned=N - n)
    # planted faults on the walk
    planted = caught = 0
    mid = (N + low) // 2
    for name, is_int in HEADER_FIELDS:                       # every field of one header in the middle
        hd = dict(headers); h = dict(hd[mid]); v = h[name]
        h[name] = hex(int(v, 16) + 1) if is_int else v[:-1] + ("0" if v[-1] != "0" else "1"); hd[mid] = h
        planted += 1; b, r = walk(hd, signed["executionBlockHash"]); caught += (b is not None and min(targets) not in r)
    hd = dict(headers); hd[mid] = headers[mid - 1]; planted += 1; b, r = walk(hd, signed["executionBlockHash"]); caught += b is not None
    bad = signed["executionBlockHash"][:-1] + ("0" if signed["executionBlockHash"][-1] != "0" else "1")
    planted += 1; b, r = walk(headers, bad); caught += b == N
    hd = dict(headers); h = dict(hd[low]); h["stateRoot"] = h["stateRoot"][:-1] + ("0" if h["stateRoot"][-1] != "0" else "1"); hd[low] = h
    planted += 1; b, r = walk(hd, signed["executionBlockHash"]); caught += b == low
    out["walkFaults"] = {"planted": planted, "caught": caught}
    check("planted faults break the walk", planted == caught, planted=planted, caught=caught)

    # ---- method 2: EIP-2935 under the signed state root
    sl = [slot_hex(n % RING) for n in sorted(targets)]
    pr = rpcu.call(prpc, "eth_getProof", [HISTORY, sl, hex(N)]); json.dump(pr, open(os.path.join(rawd, f"proof-2935-targets-{N}.json"), "w"))
    acct = prove_account(root, HISTORY, pr)
    for n, s, sp in zip(sorted(targets), sl, pr["storageProof"]):
        v = slot_hex(prove_slot(acct["storageRoot"], s, sp))
        check(f"EIP-2935 word for block {n} proven under the signed state root equals cycle 40's hash", v == targets[n] and N - RING <= n < N, proven=v, ringSlot=n % RING)
    # the ring word alone does not say which block number wrote it; the window check above (n within 8191 of N) does

    # ---- the claims, at the blocks cycle 40 used and at the signed block
    def proofs_at(n, state_root, address, slots):
        last = None
        for u in [prpc] + ([prpc2] if prpc2 else []):
            try:
                p = rpcu.call(u, "eth_getProof", [address, slots, hex(n)])
                a = prove_account(state_root, address, p)
                if a is None: raise RuntimeError("account absent")
                code = hx(rpcu.call(u, "eth_getCode", [address, hex(n)]))
                if keccak(code) != a["codeHash"]: raise RuntimeError("code does not match proven code hash")
                json.dump(p, open(os.path.join(rawd, f"proof-{address[:10]}-{n}.json"), "w"))
                return a, [prove_slot(a["storageRoot"], s, sp) for s, sp in zip(slots, p["storageProof"])], code, u
            except Exception as e: last = e
        raise RuntimeError(f"no proof for {address} at {n}: {last}")
    # Arbitrum One
    for label, n, sroot in (("cycle 40 block", arb["block"], hx(headers[arb["block"]]["stateRoot"])), ("signed block", N, root)):
        a, v, code, u = proofs_at(n, sroot, ROLLUP, [slot_hex(104), slot_hex(116)])
        row = {"block": n, "stateRootSource": "header reached by the walk" if n != N else "signed execution header", "slot104": slot_hex(v[0]), "slot116": slot_hex(v[1]),
               "storageRoot": "0x" + a["storageRoot"].hex(), "codeHash": "0x" + a["codeHash"].hex(), "proofFrom": u}
        out.setdefault("arbitrum", {})[label] = row
        if n != N:
            check("Arbitrum One rollup slots 104 and 116 proven at cycle 40's block equal cycle 40's words", row["slot104"] == arb["nonzeroSlots"]["104"] and row["slot116"] == arb["nonzeroSlots"]["116"]
                  and row["storageRoot"] == arb["account"]["storageRoot"] and row["codeHash"] == arb["account"]["codeHash"], **row)
        else:
            check("Arbitrum One rollup slot 104 (wasmModuleRoot) proven under the signed state root is unchanged", row["slot104"] == arb["nonzeroSlots"]["104"], **row)
            out["arbitrum"]["latestConfirmedMovedSinceCycle40"] = row["slot116"] != arb["nonzeroSlots"]["116"]
    # Celo dispute game
    gp = game["game"]["proxy"]; claim = hx(game["rootClaim"]); creator = hx(game["gameCreator()"])[12:]
    for label, n, sroot in (("cycle 40 block", celo["l1Block"], hx(headers[celo["l1Block"]]["stateRoot"])), ("signed block", N, root)):
        a, v, code, u = proofs_at(n, sroot, gp, [slot_hex(i) for i in range(4)])
        off = code.find(claim)
        row = {"block": n, "codeBytes": len(code), "codeHash": "0x" + a["codeHash"].hex(), "rootClaimOffsetInCode": off,
               "creatorPrecedesClaim": off >= 20 and code[off - 20:off] == creator, "slots": [slot_hex(x) for x in v], "proofFrom": u}
        w0 = v[0].to_bytes(32, "big")
        created, resolved = int(game["createdAt()"], 16), int(game["resolvedAt()"], 16)
        row["slot0HoldsCreatedAt"] = created.to_bytes(8, "big") in w0; row["slot0HoldsResolvedAt"] = resolved.to_bytes(8, "big") in w0
        # layout read from the word itself: createdAt in the low 8 bytes, resolvedAt in the next 8, status in the next byte
        row["decoded"] = {"createdAt": v[0] & (2**64 - 1), "resolvedAt": (v[0] >> 64) & (2**64 - 1), "status": (v[0] >> 128) & 0xff}
        out.setdefault("celoGame", {})[label] = row
        check(f"Celo game {gp[:10]} at {label}: root claim sits in the proven code after the creator, and slot 0 holds createdAt, resolvedAt and status 2",
              off >= 0 and row["creatorPrecedesClaim"] and row["decoded"] == {"createdAt": created, "resolvedAt": resolved, "status": game["status"]}, **{k: row[k] for k in ("block", "codeHash", "rootClaimOffsetInCode", "decoded")})
    for u in out["endpoints"]: out["endpoints"][u]["after"] = rpcu.call(u, "web3_clientVersion", [])
    json.dump(out, open(outp, "w"), indent=1); print("ok", out["ok"]); sys.exit(0 if out["ok"] else 1)

if __name__ == "__main__": main()
