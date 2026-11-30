"""Offline rerun of saved ranges: proofs are verified again against the saved headers, the model is run
again on the proven words, and coverage is counted. Needs no network, so a stranger can rerun it after
the nodes have pruned the state. Also used to plant faults in the model (see faults()).

usage: recheck.py coverage            every saved range, coverage table to out/coverage.json
       recheck.py faults              plant faults in the verifier's own model, report how many are caught
"""
import json, os, sys, glob
import replay, model as m
from vlib import hx

HERE = replay.HERE


def offline(rawdir, chain):
    L = lambda f: json.load(open(os.path.join(rawdir, f)))
    logs, traces, hpre, hpost, ppre, ppost = L("logs.json"), L("traces.json"), L("header_pre.json"), L("header_post.json"), L("proof_pre.json"), L("proof_post.json")
    hdrs = {int(hpre["number"], 16): hpre, int(hpost["number"], 16): hpost}
    settled = replay.CFG[chain]["settled"]
    norm = (lambda s: s & ~(1 << 248)) if settled else (lambda s: s)
    def by_key(p): return {int(e["key"], 16): e for e in p["storageProof"]}
    kpre, kpost = by_key(ppre), by_key(ppost)
    state = {}
    def rpc(url, method, params, **kw):
        if method == "eth_getLogs": return logs
        if method == "debug_traceTransaction": return traces[params[0]]
        if method == "eth_getStorageAt": return kpre[norm(int(params[1], 16))]["value"]
        if method == "eth_getBlockByNumber":
            n = int(params[0], 16)
            return hdrs.get(n, {"settledHeight": "0x0"})
        if method == "eth_getProof":
            n = int(params[2], 16); src, k = (ppre, kpre) if n == state["pre"] else (ppost, kpost)
            return dict(accountProof=src["accountProof"], storageProof=[k[int(x, 16)] for x in params[1]])
        raise RuntimeError(method)
    return rpc, state


def rerun(rawdir, chain, pre, post):
    rpc, state = offline(rawdir, chain); state["pre"] = pre
    old = replay.rpc; replay.rpc = rpc
    try:
        r = replay.Range(chain, pre, post, "offline", rawdir)
        r.save = lambda name, obj: None
        rep = r.run()
    finally:
        replay.rpc = old
    return rep


def saved_ranges():
    out = []
    for f in sorted(glob.glob(os.path.join(HERE, "out", "*-*.json"))):
        base = os.path.basename(f)
        if not base[0].isdigit(): continue
        chain = int(base.split("-")[0]); tag = base.split("-", 1)[1][:-5]
        for rep in json.load(open(f)):
            if not rep.get("ok"): continue
            n = rep.get("targetBlock", rep["post"])
            rawdir = os.path.join(HERE, "raw", str(chain), f"{tag}-{n}")
            if os.path.exists(os.path.join(rawdir, "proof_post.json")): out.append((chain, rep["pre"], rep["post"], rawdir))
    return out


def coverage():
    cov = {}
    orig_cross, orig_flip = m.crossTick, m.flipTick
    for chain, pre, post, rawdir in saved_ranges():
        c = cov.setdefault(chain, dict(ranges=0, ok=0, swaps=0, exactOut=0, exactIn=0, zeroForOne=0, oneForZero=0, multiStep=0, ticksCrossed=0,                                       protocolFeeSwaps=0, adds=0, removes=0, pokes=0, feesOwed=0,
                                       flips=0, mint=0, burn=0, transfer=0, initialize=0, donate=0, words=0, wordsChanged=0, mismatches=0, skippedHooked=0, txs=set()))
        cnt = dict(cross=0, flip=0)
        def cross(*a, **k): cnt["cross"] += 1; return orig_cross(*a, **k)
        def flip(*a, **k): cnt["flip"] += 1; return orig_flip(*a, **k)
        m.crossTick, m.flipTick = cross, flip
        try: rep = rerun(rawdir, chain, pre, post)
        finally: m.crossTick, m.flipTick = orig_cross, orig_flip
        c["ranges"] += 1; c["ok"] += 1 if rep.get("ok") else 0
        if not rep.get("ok"): print("NOT OK offline", rawdir, rep.get("error"), rep.get("wordsMismatch")); continue
        c["words"] += rep["wordsWritten"]; c["wordsChanged"] += rep["wordsWrittenChanged"]; c["mismatches"] += len(rep["wordsMismatch"])
        c["ticksCrossed"] += cnt["cross"]; c["flips"] += cnt["flip"]; c["skippedHooked"] += rep["skippedHooked"]
        for s in rep["swapDetail"]:
            c["swaps"] += 1; c["txs"].add(s["tx"])
            c["exactOut" if s["exactOut"] else "exactIn"] += 1
            c["zeroForOne" if s["zeroForOne"] else "oneForZero"] += 1
            if s["steps"] > 1: c["multiStep"] += 1
            if int(s["toProtocol"]) > 0: c["protocolFeeSwaps"] += 1
        for d in rep["modDetail"]:
            c["txs"].add(d["tx"])
            a0, a1 = int(d["delta0"]), int(d["delta1"])
            if a0 < 0 or a1 < 0: c["adds"] += 1
            elif a0 > 0 or a1 > 0: c["removes"] += 1
            else: c["pokes"] += 1
            if int(d["fees0"]) > 0 or int(d["fees1"]) > 0: c["feesOwed"] += 1
        for k in ("mint", "burn", "transfer", "initialize", "donate"): c[k] += rep["ops"].get(k, 0)
    for c in cov.values(): c["txs"] = len(c["txs"])
    json.dump(cov, open(os.path.join(HERE, "out", "coverage.json"), "w"), indent=1)
    print(json.dumps(cov, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "coverage": coverage()


# ------------------------------------------------------------------ faults planted in the verifier's own model
def fault_models():
    M, T = m.M, m.T255
    def alt(name, attr, bad):
        """bad(orig, *args) returns the faulty result; a hit is counted when it differs from the true one"""
        return dict(name=name, attr=attr, bad=bad)
    sgn = m.s
    return [
        alt("mulDivRoundingUp does not round up", "mulDivRoundingUp", lambda o, a, b, d: m.mulDiv(a, b, d)),
        alt("MULMOD off by one for a wide product with modulus 2^256-1", "mulmod", lambda o, a, b, n: (o(a, b, n) + 1) & M if n == M and a * b > M else o(a, b, n)),
        alt("MULMOD returns the low half for a wide product", "mulmod", lambda o, a, b, n: (a * b) & M if n and a * b > M else o(a, b, n)),
        alt("SAR fills with zeros", "sar", lambda o, n, x: (x >> n if n < 256 else 0)),
        alt("SDIV rounds toward minus infinity", "sdiv", lambda o, a, b: m.u(sgn(a) // sgn(b)) if sgn(b) else 0),
        alt("SMOD takes the sign of the divisor", "smod", lambda o, a, b: m.u(sgn(a) % sgn(b)) if sgn(b) else 0),
        alt("SIGNEXTEND from byte 2 does not extend", "signextend", lambda o, b, x: x & 0xFFFFFF if b == 2 else o(b, x)),
        alt("SIGNEXTEND from byte 15 does not extend", "signextend", lambda o, b, x: x & m.U128 if b == 15 else o(b, x)),
        alt("BYTE counts from the low end", "byte", lambda o, i, x: (x >> (8 * i)) & 0xFF if i < 32 else 0),
        alt("LT compares as signed", "lt", lambda o, a, b: 1 if sgn(a) < sgn(b) else 0),
        alt("GT compares as signed", "gt", lambda o, a, b: 1 if sgn(a) > sgn(b) else 0),
        alt("DIV off by one for divisors of four limbs", "div", lambda o, a, b: (o(a, b) + 1) & M if b >> 192 else o(a, b)),
        alt("DIV off by one for dividends above 2^255", "div", lambda o, a, b: (o(a, b) + 1) & M if b and a >> 255 else o(a, b)),
        alt("divRoundingUp does not round up", "divRoundingUp", lambda o, x, y: m.div(x, y)),
        alt("fee growth quotient off by one", "simpleMulDiv", lambda o, a, b, d: (o(a, b, d) + 1) & M if a else o(a, b, d)),
        alt("MUL keeps the low 255 bits of a wrapping product", "mul", lambda o, a, b: o(a, b) & (T - 1) if a * b > M else o(a, b)),
        alt("SUB borrows wrongly below zero", "sub", lambda o, a, b: (o(a, b) + 1) & M if b > a else o(a, b)),
        alt("tick of a price is the lower candidate always", "getTickAtSqrtPrice", lambda o, p: o(p) - (1 if m.getSqrtPriceAtTick(o(p)) == p else 0)),
        alt("SHL by 255 or more returns the operand", "shl", lambda o, n, x: x if n >= 255 else o(n, x)),
        alt("KECCAK of a position key drops the salt", "position_key", lambda o, ow, lo, up, salt: o(ow, lo, up, b"\0" * 32) if salt != b"\0" * 32 else o(ow, lo, up, salt)),
    ]


def faults():
    ranges = []
    for chain, pre, post, rawdir in saved_ranges():
        rpc, state = offline(rawdir, chain); state["pre"] = pre
        old = replay.rpc; replay.rpc = rpc
        try:
            r = replay.Range(chain, pre, post, "offline", rawdir); r.save = lambda name, obj: None
            rep = r.run()
        finally: replay.rpc = old
        if rep.get("ok"): ranges.append((chain, r))
    print("ranges", len(ranges), flush=True)
    out = []
    for fm in fault_models():
        orig = getattr(m, fm["attr"]); hits = [0]
        def wrapped(*a, _o=orig, _b=fm["bad"]):
            t = _o(*a); f = _b(_o, *a)
            if f != t: hits[0] += 1
            return f
        row = dict(fault=fm["name"], byChain={})
        for chain, r in ranges:
            b = row["byChain"].setdefault(str(chain), dict(ranges=0, exposed=0, caught=0))
            b["ranges"] += 1; hits[0] = 0
            setattr(m, fm["attr"], wrapped)
            try:
                st = m.Storage(pre=r.vpre)
                try:
                    r.execute(st); bad = any(r.vpost[k] != v for k, v in st.writes.items())
                except (m.Revert, KeyError, RecursionError, ZeroDivisionError, OverflowError, ValueError):
                    bad = True
            finally: setattr(m, fm["attr"], orig)
            if hits[0]:
                b["exposed"] += 1; b["caught"] += 1 if bad else 0
            elif bad: b["caughtWithoutCountedHit"] = b.get("caughtWithoutCountedHit", 0) + 1
        out.append(row); print(json.dumps(row), flush=True)
    json.dump(out, open(os.path.join(HERE, "out", "own_faults.json"), "w"), indent=1)
    exp = sum(1 for r in out if any(b["exposed"] for b in r["byChain"].values()))
    caught = sum(1 for r in out if any(b["caught"] for b in r["byChain"].values()))
    print(json.dumps(dict(models=len(out), exposedSomewhere=exp, caughtSomewhere=caught)))


if __name__ == "__main__" and sys.argv[1] == "faults": faults()
