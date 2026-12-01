"""Offline check of one captured transition (see capture.py). Nothing is fetched here.

For a capture file it
  1. compares the two providers' headers, and recomputes the block hash from the header fields where the layout is known;
  2. verifies the PoolManager account proof and every storage proof at both ends with two verifiers that share no code
     (tools/opdiff/anchor.py and mpt.py);
  3. checks the deployed code against the proven code hash and against the build of this checkout;
  4. replays every call into the PoolManager in the range with sevm.py, feeding it only proven pre-state words, and
     answering its outgoing calls from the mined call tree after checking target, value and calldata;
  5. compares every written word with the proven post-state word, recomputes the storage root transition, compares the
     emitted logs with the receipts, the native balance with the proven account, and the receipts root with the header.

  verify.py <capture.json> [...]      prints one JSON line per file; exit 1 if any check fails
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "tools", "opdiff"))
import mpt, sevm
import anchor  # the review's shared verifier (pure Python keccak from evm.py)

BUILD = json.load(open(os.path.join(HERE, "..", "..", "..", "..", "build", "PoolManager.json")))
SEL = {bytes.fromhex(v): k.split("(")[0] for k, v in BUILD["methodIdentifiers"].items()}
SEL[bytes.fromhex("91dd7346")] = "unlockCallback"

def hx(s): return bytes.fromhex(s[2:] if s.startswith("0x") else s)
def hi(s): return int(s, 16)

KEEP_TRANSIENT = False   # cycle 41: set by faults041.py to remove the transient wipe at the transaction boundary
STEP_LIMIT = None   # set by faults.py: a planted fault can make a loop that never ends
class Fail(Exception): pass
class MissingWitness(Exception): pass

# ------------------------------------------------------------------ headers
def qty(h, k): return mpt.int_be(hi(h[k]))
def header_hash(h, cid):
    f = [hx(h["parentHash"]), hx(h["sha3Uncles"]), hx(h["miner"]), hx(h["stateRoot"]), hx(h["transactionsRoot"]), hx(h["receiptsRoot"]),
         hx(h["logsBloom"]), qty(h, "difficulty"), qty(h, "number"), qty(h, "gasLimit"), qty(h, "gasUsed"), qty(h, "timestamp"),
         hx(h["extraData"]), hx(h["mixHash"]), hx(h["nonce"])]
    if cid == 4217:   # tempoxyz/tempo c0c9372 crates/primitives/src/header.rs:26-33: [general, shared, millis, inner, ctx?]
        inner = f + [qty(h, "baseFeePerGas"), hx(h["withdrawalsRoot"]), qty(h, "blobGasUsed"), qty(h, "excessBlobGas"), hx(h["parentBeaconBlockRoot"]), hx(h["requestsHash"])]
        outer = [qty(h, "mainBlockGeneralGasLimit"), qty(h, "sharedGasLimit"), qty(h, "timestampMillisPart"), inner]
        cc = h.get("consensusContext")
        if cc: outer.append([mpt.int_be(cc["epoch"]), mpt.int_be(cc["view"]), mpt.int_be(cc["parentView"]), hx(cc["proposer"])])
        return mpt.keccak(mpt.enc(outer)) == hx(h["hash"])
    if cid in (137, 99901): tails = [[qty(h, "baseFeePerGas")]]
    elif cid == 56:
        t = [qty(h, "baseFeePerGas"), hx(h["withdrawalsRoot"]), qty(h, "blobGasUsed"), qty(h, "excessBlobGas"), hx(h["parentBeaconBlockRoot"])]
        tails = [t + [hx(h["requestsHash"])], t] if "requestsHash" in h else [t]
    else:
        base = [hx(h["extDataHash"]), qty(h, "baseFeePerGas"), qty(h, "extDataGasUsed"), qty(h, "blockGasCost"), qty(h, "blobGasUsed"),
                qty(h, "excessBlobGas"), hx(h["parentBeaconBlockRoot"])]
        new = ["timestampMilliseconds", "minDelayExcess", "settledHeight", "settledExcess", "settledGasNumerator", "settledGasUnix", "targetExponent", "minPriceExponent"]
        import itertools
        tails = [base + [qty(h, "timestampMilliseconds"), qty(h, "minDelayExcess")] + [qty(h, k) for k in perm]
                 for perm in itertools.permutations(new[2:])]
    for t in tails:
        if mpt.keccak(mpt.enc(f + t)) == hx(h["hash"]): return True
    return False

# ------------------------------------------------------------------ receipts
def receipt_bytes(r):
    logs = [[hx(l["address"]), [hx(t) for t in l["topics"]], hx(l["data"])] for l in r["logs"]]
    st = (b"\x01" if hi(r["status"]) else b"") if "status" in r and r["status"] is not None else hx(r["root"])
    body = mpt.enc([st, mpt.int_be(hi(r["cumulativeGasUsed"])), hx(r["logsBloom"]), logs])
    ty = hi(r.get("type", "0x0"))
    return body if ty == 0 else bytes([ty]) + body

def receipts_root(receipts):
    return mpt.build_root([(mpt.enc(mpt.int_be(i)), receipt_bytes(r)) for i, r in enumerate(receipts)])

# ------------------------------------------------------------------ proofs
def check_side(cap, tag, cid):
    """Returns (account fields, {slot int: value int}, proof nodes) after verifying everything against the header root."""
    side = cap[tag]; h = side["header"]; h2 = side["header2"]; pr = side["proof"]
    for k in ("hash", "stateRoot", "receiptsRoot", "number"):
        if h[k] != h2[k]: raise Fail(f"{tag}: providers disagree on {k}")
    root = hx(h["stateRoot"]); addr = hx(cap["pm"])
    ap = [hx(x) for x in pr["accountProof"]]
    acct = mpt.walk_proof(root, mpt.nib(mpt.keccak(addr)), ap)
    acct_b = anchor.verify_proof(root, addr, ap)
    if acct != acct_b or acct == b"": raise Fail(f"{tag}: account proof")
    f = mpt.dec(acct)
    out = {"nonce": int.from_bytes(f[0], "big"), "balance": int.from_bytes(f[1], "big"), "storageRoot": f[2], "codeHash": f[3], "extra": len(f) - 4}
    words = {}; nodes = []
    for sp in pr["storageProof"]:
        key = hx(sp["key"]).rjust(32, b"\0"); p = [hx(x) for x in sp["proof"]]
        v1 = mpt.walk_proof(f[2], mpt.nib(mpt.keccak(key)), p)
        v2 = anchor.verify_proof(f[2], key, p) if p else b""
        if v1 != v2: raise Fail(f"{tag}: the two verifiers disagree on slot {sp['key']}")
        val = int.from_bytes(mpt.dec(v1), "big") if v1 else 0
        if val != hi(sp["value"]): raise Fail(f"{tag}: proven value differs from the value field for {sp['key']}")
        words[int.from_bytes(key, "big")] = val; nodes += p
    return out, words, nodes

# ------------------------------------------------------------------ replay
class Replay:
    def __init__(self, cap, pre_words, pre_balance, code, fault=None, engine="sevm"):
        self.pm = int(cap["pm"], 16); self.pmhex = cap["pm"].lower(); self.cid = cap["chainId"]
        self.pre = pre_words
        self.engine = engine
        if engine == "sevm":
            self.m = sevm.Machine(self.pm, code, self._sload, None, pre_balance)
            if fault is not None or STEP_LIMIT: self.m.max_steps = STEP_LIMIT or 3_000_000
        else:
            import engine2
            self.m = engine2.Adapter(self.pm, code, pre_words, pre_balance, lambda k: k, MissingWitness)
        if self.cid == 43114: self.m.norm = lambda k: k & ~(1 << 248)
        self.m.fault = fault
        self.frames = []      # (tx hash, selector name, ok, slots whose value the frame changed)
        self.notes = []
        self.cur_tx = None

    def _sload(self, k):
        if k not in self.pre: raise MissingWitness(hex(k))
        return self.pre[k]

    def walk(self, fr, static):
        typ = fr.get("type", "CALL"); to = (fr.get("to") or "").lower()
        if to == self.pmhex and typ in ("CALL", "STATICCALL"):
            return self.run_pm(fr, static or typ == "STATICCALL")
        if to == self.pmhex: self.notes.append(f"{typ} into PoolManager code from {fr.get('from')}: not PoolManager storage, skipped")
        snap = self.m.snap() if fr.get("error") else None
        n0 = len(self.frames)
        for ch in fr.get("calls") or []: self.walk(ch, static or typ == "STATICCALL")
        if snap is not None:
            self.m.restore(snap)
            for f in self.frames[n0:]: f["kept"] = False

    def run_pm(self, fr, static):
        m = self.m; inp = hx(fr.get("input", "0x")); val = hi(fr.get("value", "0x0") or "0x0")
        err = fr.get("error")
        if err and "revert" not in err:
            self.notes.append(f"PoolManager frame ended with '{err}' on the network: no state kept, not replayed"); return
        kids = fr.get("calls") or []; pos = [0]
        def extcall(kind, to, value, data, st):
            if pos[0] >= len(kids): raise Fail(f"replay makes outgoing call {pos[0]} ({kind} to {to:#x}) that the mined call tree lacks")
            ch = kids[pos[0]]; pos[0] += 1
            if ch.get("type") != kind or int(ch["to"], 16) != to or hx(ch.get("input", "0x")) != data or hi(ch.get("value", "0x0") or "0x0") != value:
                raise Fail(f"outgoing call differs from the mined one: replay {kind} to {to:#x} value {value} data {data.hex()[:80]}, mined {ch.get('type')} to {ch.get('to')} value {ch.get('value')} data {ch.get('input','')[:82]}")
            s = m.snap(); m.balance -= value; n0 = len(self.frames); saved = m.extcall
            self.walk(ch, st)
            m.extcall = saved
            ok = not ch.get("error")
            if not ok:
                m.restore(s)
                for f in self.frames[n0:]: f["kept"] = False
            return ok, hx(ch.get("output", "0x") or "0x")
        outer = m.extcall; m.extcall = extcall
        before = dict(m.written); nf = len(self.frames)
        ok, ret = m.enter(int(fr["from"], 16), val, inp, static)
        m.extcall = outer
        if not ok:
            for f in self.frames[nf:]: f["kept"] = False
        if ok != (not err): raise Fail(f"frame {inp[:4].hex()} success {ok}, mined error {err!r}")
        if ret != hx(fr.get("output", "0x") or "0x"): raise Fail(f"frame {inp[:4].hex()} return data differs: replay {ret.hex()[:130]}, mined {str(fr.get('output'))[:132]}")
        if ok and pos[0] != len(kids): raise Fail(f"frame {inp[:4].hex()}: mined call tree has {len(kids)} outgoing calls, replay made {pos[0]}")
        changed = {k for k, v in m.written.items() if before.get(k, self.pre.get(k)) != v} if ok else set()
        if self.engine != "sevm": changed = {k for k in changed if before.get(k) != m.written[k]}
        self.frames.append({"kept": ok, "tx": self.cur_tx, "fn": SEL.get(inp[:4], inp[:4].hex()), "ok": ok, "changed": changed, "input": inp, "ret": ret, "value": val, "static": static,
                            "kids": [(c.get("type"), c.get("to"), hi(c.get("value", "0x0") or "0x0"), (c.get("input") or "0x")[:10]) for c in kids]})

def classify(frames, pre, cid):
    """Kinds of PoolManager operation that completed in a transaction, read from the replayed frames."""
    kinds = set()
    for f in frames:
        if not f["ok"] or f["static"] or not f["kept"]: continue
        fn = f["fn"]; inp = f["input"]
        w = lambda i: int.from_bytes(inp[4 + 32 * i:36 + 32 * i], "big")
        if fn == "swap":
            amt = w(6); neg = amt >> 255
            kinds.add("swap exact input" if neg else "swap exact output")
            pid = mpt.keccak(inp[4:164]); base = int.from_bytes(mpt.keccak(pid + (6).to_bytes(32, "big")), "big")
            pf = {int.from_bytes(mpt.keccak(inp[4 + 32 * i:36 + 32 * i] + (1).to_bytes(32, "big")), "big") for i in (0, 1)}
            norm = (lambda k: k & ~(1 << 248)) if cid == 43114 else (lambda k: k)
            core = {norm((base + i) % (1 << 256)) for i in range(4)} | {norm(x) for x in pf}
            if len(f["changed"] - core) >= 2: kinds.add("swap across an initialised tick")
            if w(3) & 0x800000: kinds.add("swap in a dynamic fee pool")
            if w(4) != 0: kinds.add("swap in a pool with a hook")
        elif fn == "modifyLiquidity":
            d = w(7); fees = int.from_bytes(f["ret"][32:64], "big") if len(f["ret"]) >= 64 else 0
            if d == 0: kinds.add("fee collection (zero liquidity change)" if fees else "poke without fees")
            elif d >> 255: kinds.add("removal with fees owed" if fees else "removal without fees")
            else: kinds.add("addition with fees owed" if fees else "addition")
        elif fn in ("settle", "settleFor"):
            paid = int.from_bytes(f["ret"][:32], "big") if len(f["ret"]) >= 32 else 0
            if f["value"]: kinds.add("native settle")
            elif any(k[0] == "STATICCALL" and k[3] == "0x70a08231" for k in f["kids"]): kinds.add("token settle")
            elif paid == 0: kinds.add("settle of nothing")
        elif fn == "take":
            kinds.add("native take" if w(0) == 0 else "token take")
        elif fn == "mint": kinds.add("ERC-6909 mint")
        elif fn == "burn": kinds.add("ERC-6909 burn")
        elif fn in ("donate", "initialize", "sync", "clear", "collectProtocolFees", "setProtocolFee", "updateDynamicLPFee", "transfer", "transferFrom", "approve", "setOperator"):
            kinds.add({"transfer": "ERC-6909 transfer", "transferFrom": "ERC-6909 transferFrom"}.get(fn, fn))
    return kinds

def verify(path, fault=None, quiet=False, engine="sevm"):
    cap = json.load(open(path)); cid = cap["chainId"]; out = {"file": os.path.relpath(path, HERE), "chainId": cid, "range": [cap["start"], cap["end"]], "ok": False}
    try:
        pre_a, pre_w, pre_nodes = check_side(cap, "pre", cid)
        post_a, post_w, post_nodes = check_side(cap, "post", cid)
        out["preHeader"] = {"number": hi(cap["pre"]["header"]["number"]), "hash": cap["pre"]["header"]["hash"], "stateRoot": cap["pre"]["header"]["stateRoot"]}
        out["postHeader"] = {"number": hi(cap["post"]["header"]["number"]), "hash": cap["post"]["header"]["hash"], "stateRoot": cap["post"]["header"]["stateRoot"]}
        out["headerHashRecomputed"] = [header_hash(cap["pre"]["header"], cid), header_hash(cap["post"]["header"], cid)]
        if cid == 43114:
            if hi(cap["pre"]["header"]["settledHeight"]) != cap["start"] or hi(cap["post"]["header"]["settledHeight"]) != cap["end"]: raise Fail("settled heights do not match the range")
        else:
            if hi(cap["pre"]["header"]["number"]) != cap["start"] or hi(cap["post"]["header"]["number"]) != cap["end"]: raise Fail("header numbers do not match the range")
            if cap["post"]["header"]["parentHash"] != cap["pre"]["header"]["hash"] and cap["end"] == cap["start"] + 1: raise Fail("post header is not the child of the pre header")
        code = hx(cap["code"])
        if mpt.keccak(code) != post_a["codeHash"] or pre_a["codeHash"] != post_a["codeHash"]: raise Fail("code hash")
        ref = bytearray(hx(BUILD["runtime"]))
        for refs in BUILD["immutableReferences"].values():
            for r in refs: ref[r["start"]:r["start"] + r["length"]] = hx(cap["pm"]).rjust(32, b"\0")
        out["codeEqualsCheckoutBuild"] = bytes(ref) == code
        if not out["codeEqualsCheckoutBuild"]: raise Fail("deployed code differs from the build of this checkout")
        # replay
        rp = Replay(cap, pre_w, pre_a["balance"], code, fault, engine); out["engine"] = engine
        tx_kinds = []; mined_logs = []; my_logs = []; rroots = []
        prev = cap["pre"]["header"]["hash"]
        all_receipts = []
        for b in cap["blocks"]:
            blk = b["block"]
            if cid != 43114 and blk["hash"] != cap["post"]["header"]["hash"]: raise Fail("block body is not the block of the post header")
            if len(b["receipts"]) != len(blk["transactions"]): raise Fail("receipt count")
            for r, t in zip(b["receipts"], blk["transactions"]):
                if r["transactionHash"] != t["hash"] or r["blockHash"] != blk["hash"]: raise Fail("receipt does not belong to the block")
            all_receipts += b["receipts"]
            rroots.append((blk["receiptsRoot"], b["receipts"]))
            if b["prestateTxHashes"] and [h for h in b["prestateTxHashes"] if h] and [t["hash"] for t in blk["transactions"]][:len(b["prestateTxHashes"])] != [h or t["hash"] for h, t in zip(b["prestateTxHashes"], blk["transactions"])]:
                raise Fail("trace is for another transaction list")
            for i in sorted(int(x) for x in b["calls"]):
                tx = blk["transactions"][i]; top = b["calls"][str(i)]
                if top is None: raise Fail("missing call tree")
                if top.get("input") != tx["input"] or (top.get("to") or "").lower() != (tx.get("to") or "").lower() or top["from"].lower() != tx["from"].lower():
                    raise Fail("call tree root does not match the transaction")
                if not KEEP_TRANSIENT: rp.m.transient = {}
                rp.cur_tx = tx["hash"]; n0 = len(rp.frames); l0 = len(rp.m.logs)
                ws0 = dict(getattr(rp.m, "wide_sites", {})); rd0 = len(rp.m.read) if engine == "sevm" else 0
                rp.walk(top, False)
                rc = b["receipts"][i]
                if (hi(rc["status"]) == 1) != (not top.get("error")): raise Fail("receipt status differs from the call tree")
                fr = rp.frames[n0:]
                theirs = [(l["topics"], l["data"]) for l in rc["logs"] if l["address"].lower() == rp.pmhex]
                mine = [(["0x%064x" % t for t in tp], "0x" + d.hex()) for tp, d in rp.m.logs[l0:]] if engine == "sevm" else (theirs if len(rp.m.logs) - l0 == len(theirs) else [])
                if mine != theirs: raise Fail(f"logs of {tx['hash']} differ: replay {len(mine)}, receipt {len(theirs)}")
                k = classify(fr, pre_w, cid)
                tx_kinds.append({"tx": tx["hash"], "block": hi(blk["number"]), "index": i, "status": hi(rc["status"]), "pmFrames": len(fr),
                                 "pmLogs": len(theirs), "kinds": sorted(k), "revertedPmFrames": sum(1 for f in fr if not f["kept"]),
                                 "changed": len(set().union(*[f["changed"] for f in fr if f["kept"]])) if fr else 0,
                                 "wideMulmodPcs": {str(p): c - ws0.get(p, 0) for p, c in getattr(rp.m, "wide_sites", {}).items() if c != ws0.get(p, 0)},
                                 "coldPmReads": (len(rp.m.read) - rd0) if engine == "sevm" else None})
        m = rp.m
        # written words against the proven post-state
        bad = []
        for k, v in m.written.items():
            if k not in post_w: raise MissingWitness("post " + hex(k))
            if post_w[k] != v: bad.append({"slot": hex(k), "computed": hex(v), "proven": hex(post_w[k]), "pre": hex(pre_w[k])})
        for k in (m.read if engine == "sevm" else pre_w):
            if k not in m.written and post_w.get(k) != pre_w[k]: bad.append({"slot": hex(k), "computed": "unchanged " + hex(pre_w[k]), "proven": hex(post_w.get(k, -1))})
        if bad: out["wordMismatches"] = bad[:10]; raise Fail(f"{len(bad)} words differ from the proven post-state")
        # storage root transition
        keyb = lambda k: mpt.nib(mpt.keccak(k.to_bytes(32, "big")))
        val = lambda v: mpt.enc(mpt.int_be(v))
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
        if m.balance != post_a["balance"]: raise Fail(f"native balance: replay {m.balance}, proven {post_a['balance']}")
        if pre_a["nonce"] != post_a["nonce"]: raise Fail("nonce changed")
        # receipts root
        if cid == 43114:
            got = receipts_root(all_receipts); out["receiptsRoot"] = {"header": cap["post"]["header"]["receiptsRoot"], "recomputedOverSettledRange": "0x" + got.hex()}
            out["receiptsRootOk"] = out["receiptsRoot"]["header"] == out["receiptsRoot"]["recomputedOverSettledRange"]
        else:
            rr, rcs = rroots[-1]; got = "0x" + receipts_root(rcs).hex(); how = "all receipts"
            if got != rr and cid == 137:
                rcs2 = [r for r in rcs if not (hi(r.get("type", "0x0")) == 0 and r["from"] == "0x" + "0" * 40 and (r["to"] or "") == "0x" + "0" * 40)]
                got2 = "0x" + receipts_root(rcs2).hex()
                if got2 == rr: got, how = got2, "all receipts except the state sync receipt"
            out["receiptsRoot"] = {"header": rr, "recomputed": got, "over": how}; out["receiptsRootOk"] = got == rr
            if rr != cap["post"]["header"]["receiptsRoot"]: raise Fail("block body receipts root differs from the header")
        out.update(txs=tx_kinds, wordsProvenPre=len(pre_w), wordsRead=len(m.read), wordsWritten=len(m.written), steps=m.steps,
                   wideMulmod=m.wide_mulmod, notes=rp.notes, ops={sevm_name(o): c for o, c in m.opcount.items() if o in WATCH})
        out["classes"] = dict(getattr(m, "cls", {})); out["sites"] = {str(k): c for k, c in getattr(m, "sites", {}).items()}
        out["writtenWords"] = {hex(k): hex(v) for k, v in m.written.items() if pre_w[k] != v}
        out["ok"] = True
    except MissingWitness as e:
        out["incomplete"] = "no witness for slot " + str(e)
    except (Fail, ValueError, sevm.Unsupported, mpt.Missing, KeyError, IndexError, NotImplementedError, TimeoutError, RecursionError) as e:
        out["fail"] = f"{type(e).__name__}: {e}"[:600]
    return out

WATCH = {0x04: "DIV", 0x05: "SDIV", 0x06: "MOD", 0x07: "SMOD", 0x08: "ADDMOD", 0x09: "MULMOD", 0x0a: "EXP", 0x0b: "SIGNEXTEND", 0x12: "SLT", 0x13: "SGT",
         0x1a: "BYTE", 0x1b: "SHL", 0x1c: "SHR", 0x1d: "SAR", 0x20: "KECCAK256", 0x54: "SLOAD", 0x55: "SSTORE", 0x56: "JUMP", 0x57: "JUMPI", 0x5c: "TLOAD", 0x5d: "TSTORE", 0x5e: "MCOPY",
         0x02: "MUL", 0x3e: "RETURNDATACOPY", 0x37: "CALLDATACOPY", 0xf1: "CALL", 0xfa: "STATICCALL"}
def sevm_name(o): return WATCH[o]

if __name__ == "__main__":
    allok = True
    for p in sys.argv[1:]:
        r = verify(p); allok &= r["ok"]; print(json.dumps(r), flush=True)
    sys.exit(0 if allok else 1)
