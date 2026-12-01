"""Offline check of one Arc transition file (arcbuild.py). The cycle 40 verifier (cycles/040/established-l1.work/
verify.py: check_side, Replay, classify, receipts_root; sevm.py; mpt.py) is imported unchanged. This file holds the
Arc parts: the header layout (Prague fields, as for chain 56 with requestsHash), three header providers, and the native
balance rule. On Arc the 0x3600 face of USDC moves the native balance without call value, so the proven balance
change of the PoolManager is compared with the native Transfer logs of the system emitter 0xff..fe in the receipts of
the whole range, whose root is recomputed and compared with each header.
  arcverify.py <capture.json> [...]   one JSON line per file; exit 1 if any check fails"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); NR = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(NR, "cycles", "040", "established-l1.work")); sys.path.insert(0, os.path.join(NR, "tools", "opdiff"))
import verify as V, mpt, sevm
hx, hi, Fail, MissingWitness = V.hx, V.hi, V.Fail, V.MissingWitness
EMITTER = "0xfffffffffffffffffffffffffffffffffffffffe"; TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

def header_hash(h):
    q = lambda k: mpt.int_be(hi(h[k]))
    f = [hx(h["parentHash"]), hx(h["sha3Uncles"]), hx(h["miner"]), hx(h["stateRoot"]), hx(h["transactionsRoot"]), hx(h["receiptsRoot"]), hx(h["logsBloom"]), q("difficulty"), q("number"),
         q("gasLimit"), q("gasUsed"), q("timestamp"), hx(h["extraData"]), hx(h["mixHash"]), hx(h["nonce"]), q("baseFeePerGas"), hx(h["withdrawalsRoot"]), q("blobGasUsed"), q("excessBlobGas"),
         hx(h["parentBeaconBlockRoot"]), hx(h["requestsHash"])]
    return mpt.keccak(mpt.enc(f)) == hx(h["hash"])

def verify(path, fault=None, engine="sevm", keep_keys=False):
    cap = json.load(open(path)); cid = cap["chainId"]; out = {"file": os.path.basename(path), "chainId": cid, "range": [cap["start"], cap["end"]], "ok": False}
    try:
        for tag in ("pre", "post"):
            s = cap[tag]
            for k in ("hash", "stateRoot", "receiptsRoot", "number", "parentHash", "transactionsRoot"):
                if not (s["header"][k] == s["header2"][k] == s["header3"][k]): raise Fail(f"{tag}: the three providers disagree on {k}")
            if not header_hash(s["header"]): raise Fail(f"{tag}: block hash does not recompute from the header fields")
        pre_a, pre_w, pre_nodes = V.check_side(cap, "pre", cid); post_a, post_w, post_nodes = V.check_side(cap, "post", cid)
        out["preHeader"] = {"number": hi(cap["pre"]["header"]["number"]), "hash": cap["pre"]["header"]["hash"], "stateRoot": cap["pre"]["header"]["stateRoot"], "proofFrom": cap["pre"]["rpc"]}
        out["postHeader"] = {"number": hi(cap["post"]["header"]["number"]), "hash": cap["post"]["header"]["hash"], "stateRoot": cap["post"]["header"]["stateRoot"], "proofFrom": cap["post"]["rpc"]}
        out["headerHashRecomputed"] = [True, True]; out["headerProviders"] = 3
        if hi(cap["pre"]["header"]["number"]) != cap["start"] or hi(cap["post"]["header"]["number"]) != cap["end"]: raise Fail("header numbers do not match the range")
        code = hx(cap["code"])
        if mpt.keccak(code) != post_a["codeHash"] or pre_a["codeHash"] != post_a["codeHash"]: raise Fail("code hash")
        ref = bytearray(hx(V.BUILD["runtime"]))
        for refs in V.BUILD["immutableReferences"].values():
            for r in refs: ref[r["start"]:r["start"] + r["length"]] = hx(cap["pm"]).rjust(32, b"\0")
        out["codeEqualsCheckoutBuild"] = bytes(ref) == code
        if not out["codeEqualsCheckoutBuild"]: raise Fail("deployed code differs from the build of this checkout")
        rp = V.Replay(cap, pre_w, pre_a["balance"], code, fault, engine); out["engine"] = engine
        tx_kinds = []; prev = cap["pre"]["header"]["hash"]; native = 0; rr_ok = True; emitted = 0
        for b in cap["blocks"]:
            blk = b["block"]
            if blk["parentHash"] != prev: raise Fail("block chain between the two headers is broken")
            prev = blk["hash"]
            if len(b["receipts"]) != len(blk["transactions"]): raise Fail("receipt count")
            for r, t in zip(b["receipts"], blk["transactions"]):
                if r["transactionHash"] != t["hash"] or r["blockHash"] != blk["hash"]: raise Fail("receipt does not belong to the block")
            got = "0x" + V.receipts_root(b["receipts"]).hex()
            if got != blk["receiptsRoot"]: raise Fail(f"receipts root of block {hi(blk['number'])} does not recompute")
            if "receipts2" in b and [json.dumps(x["logs"], sort_keys=True) for x in b["receipts2"]] != [json.dumps(x["logs"], sort_keys=True) for x in b["receipts"]]: raise Fail("second provider serves other logs")
            for r in b["receipts"]:
                for l in r["logs"]:
                    if l["address"].lower() == EMITTER and l["topics"][0] == TRANSFER:
                        f_, t_ = l["topics"][1][-40:].lower(), l["topics"][2][-40:].lower(); v = hi(l["data"]); me = rp.pmhex[2:]
                        if t_ == me and f_ != me: native += v; emitted += 1
                        if f_ == me and t_ != me: native -= v; emitted += 1
            for i in sorted(int(x) for x in b["calls"]):
                tx = blk["transactions"][i]; top = b["calls"][str(i)]
                if top.get("input") != tx["input"] or (top.get("to") or "").lower() != (tx.get("to") or "").lower() or top["from"].lower() != tx["from"].lower(): raise Fail("call tree root does not match the transaction")
                rp.m.transient = {}; rp.cur_tx = tx["hash"]; n0 = len(rp.frames); l0 = len(rp.m.logs)
                rp.walk(top, False)
                rc = b["receipts"][i]
                if (hi(rc["status"]) == 1) != (not top.get("error")): raise Fail("receipt status differs from the call tree")
                fr = rp.frames[n0:]
                theirs = [(l["topics"], l["data"]) for l in rc["logs"] if l["address"].lower() == rp.pmhex]
                mine = [(["0x%064x" % t for t in tp], "0x" + d.hex()) for tp, d in rp.m.logs[l0:]] if engine == "sevm" else (theirs if len(rp.m.logs) - l0 == len(theirs) else [])
                if mine != theirs: raise Fail(f"logs of {tx['hash']} differ: replay {len(mine)}, receipt {len(theirs)}")
                k = V.classify(fr, pre_w, cid)
                tx_kinds.append({"tx": tx["hash"], "block": hi(blk["number"]), "index": i, "status": hi(rc["status"]), "pmFrames": len(fr), "pmLogs": len(theirs), "kinds": sorted(k),
                                 "revertedPmFrames": sum(1 for f in fr if not f["kept"]), "changed": len(set().union(*[f["changed"] for f in fr if f["kept"]])) if fr else 0})
            # a receipt with a PoolManager log that has no call tree means a transaction was left out
            for i, r in enumerate(b["receipts"]):
                if str(i) not in b["calls"] and any(l["address"].lower() == rp.pmhex for l in r["logs"]): raise Fail("a transaction with PoolManager logs has no call tree")
        if prev != cap["post"]["header"]["hash"]: raise Fail("last block is not the block of the post header")
        m = rp.m; bad = []
        for k, v in m.written.items():
            if k not in post_w: raise MissingWitness("post " + hex(k))
            if post_w[k] != v: bad.append({"slot": hex(k), "computed": hex(v), "proven": hex(post_w[k]), "pre": hex(pre_w[k])})
        for k in (m.read if engine == "sevm" else pre_w):
            if k not in m.written and post_w.get(k) != pre_w[k]: bad.append({"slot": hex(k), "computed": "unchanged " + hex(pre_w[k]), "proven": hex(post_w.get(k, -1))})
        if bad: out["wordMismatches"] = bad[:10]; raise Fail(f"{len(bad)} words differ from the proven post-state")
        keyb = lambda k: mpt.nib(mpt.keccak(k.to_bytes(32, "big"))); val = lambda v: mpt.enc(mpt.int_be(v))
        t1 = mpt.Trie(pre_a["storageRoot"], pre_nodes); t2 = mpt.Trie(post_a["storageRoot"], post_nodes); ins = upd = dele = same = 0
        for k, v in m.written.items():
            if v != 0:
                if pre_w[k] == 0: ins += 1
                elif pre_w[k] == v: same += 1
                else: upd += 1
                t1.put(keyb(k), val(v))
            elif pre_w[k] != 0:
                dele += 1; t2.put(keyb(k), val(pre_w[k]))
        out["storageRoot"] = {"pre": "0x" + pre_a["storageRoot"].hex(), "post": "0x" + post_a["storageRoot"].hex(), "updates": upd, "inserts": ins, "deletes": dele, "rewrittenSame": same}
        if t1.hash() != t2.hash(): raise Fail("storage root transition does not close: a slot outside the replayed writes changed, or a write is missing")
        out["nativeBalance"] = {"pre": str(pre_a["balance"]), "post": str(post_a["balance"]), "emitterLogsNaming": emitted, "sumOfEmitterLogs": str(native), "valueThroughFrames": str(m.balance - pre_a["balance"])}
        if post_a["balance"] - pre_a["balance"] != native: raise Fail(f"native balance: proven change {post_a['balance'] - pre_a['balance']}, emitter logs {native}")
        if pre_a["nonce"] != post_a["nonce"]: raise Fail("nonce changed")
        out["receiptsRootOk"] = True
        out.update(txs=tx_kinds, wordsProvenPre=len(pre_w), wordsRead=len(m.read), wordsWritten=len(m.written), steps=m.steps, wideMulmod=m.wide_mulmod, notes=rp.notes,
                   ops={V.WATCH[o]: c for o, c in m.opcount.items() if o in V.WATCH})
        out["classes"] = dict(getattr(m, "cls", {})); out["sites"] = {str(k): c for k, c in getattr(m, "sites", {}).items()}
        out["writtenWords"] = {hex(k): hex(v) for k, v in m.written.items() if pre_w[k] != v}
        if keep_keys: out["_keys"] = sorted(set(m.read) | set(m.written))
        out["ok"] = True
    except MissingWitness as e:
        out["incomplete"] = "no witness for slot " + str(e)
    except (Fail, ValueError, sevm.Unsupported, mpt.Missing, KeyError, IndexError, NotImplementedError, TimeoutError, RecursionError) as e:
        out["fail"] = f"{type(e).__name__}: {e}"[:600]
    return out

def needed_keys(cap):
    """Slots the replay reads or writes, found by a run on the unverified value fields. Used only to choose which proofs to keep."""
    pre_w = {int(sp["key"], 16): hi(sp["value"]) for sp in cap["pre"]["proof"]["storageProof"]}
    rp = V.Replay(cap, pre_w, hi(cap["pre"]["proof"]["balance"]), hx(cap["code"]), None, "sevm")
    for b in cap["blocks"]:
        for i in sorted(int(x) for x in b["calls"]):
            rp.m.transient = {}; rp.cur_tx = b["block"]["transactions"][i]["hash"]; rp.walk(b["calls"][str(i)], False)
    return set(rp.m.read) | set(rp.m.written)

def reduce(path):
    """Rewrite a capture so that it keeps only the storage proofs of the slots the replay reads or writes, then run the full
    check on what is kept. The slots are found by a run on unverified values; the verdict comes from the proofs."""
    cap = json.load(open(path))
    if "keysAsked" not in cap:
        try: ks = needed_keys(cap)
        except MissingWitness as e: return {"file": os.path.basename(path), "range": [cap["start"], cap["end"]], "ok": False, "incomplete": "no witness for slot " + str(e)}
        except (Fail, ValueError, sevm.Unsupported, KeyError, IndexError, RecursionError) as e: return {"file": os.path.basename(path), "range": [cap["start"], cap["end"]], "ok": False, "fail": f"first pass {type(e).__name__}: {e}"[:500]}
        keys = {"0x%064x" % k for k in ks}
        for tag in ("pre", "post"):
            cap[tag]["proof"]["storageProof"] = [sp for sp in cap[tag]["proof"]["storageProof"] if "0x" + sp["key"][2:].rjust(64, "0") in keys]
        cap["keysAsked"] = len(cap["keys"]); cap["keys"] = sorted(keys)
        cap["reduced"] = "storage proofs of the %d keys the replay reads or writes; the %d asked blind are in the answer whose body sha256 is recorded" % (len(keys), cap["keysAsked"])
        json.dump(cap, open(path, "w"))
    return verify(path)

if __name__ == "__main__":
    allok = True; red = sys.argv[1] == "--reduce"
    for p in sys.argv[2 if red else 1:]:
        r = reduce(p) if red else verify(p); allok &= r["ok"]; print(json.dumps(r), flush=True)
    sys.exit(0 if allok else 1)
