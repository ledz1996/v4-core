#!/usr/bin/env python3
"""cycle 049 / arc-callfrom-frames, step 1 (identity) and step 3 (value) on Arc. Read-only eth_call with overrides.

usage: python3 -I harness/step1.py <harness dir> <tree/out> <raw dir> <results dir>

runs
  identity          from = VICTIM (EOA, no code), to = X (attacker contract): 432 attempts through the 6 CallFrom
                    entry points (9 variants) x 6 ways of reaching them x 8 payloads, 256 direct calls of the
                    precompile (8 senders x 4 schemes x 8 payloads), 18 attempts with value
  no-victim-call    the same attempts with from = another EOA (the attacker's own), VICTIM never calls anything
  NEGCTL-evilmc     identity run with the code at the Multicall3From address replaced by a forwarder that passes
                    tx.origin as sender: the run must report VICTIM's claims, allowance and operator flag moved
  rule-fwd          hypothetical: Fwd at the Multicall3From address lets X choose sender, scheme and value; shows the
                    rule the node applies to the substituted caller, and the static/value rejections
  positive controls VICTIM calling Multicall3From / Memo itself (the designed use): its own claims move
"""
import json
import sys

sys.path.insert(0, sys.argv[1])
import lib  # noqa: E402
from lib import *  # noqa: E402,F401,F403

HARN, OUTD, RAW, RES = sys.argv[1:5]
lib.init(OUTD, RAW + "/step1.jsonl")
ROW = 14
COLS = ["id", "okMask", "retlen", "head", "rec.n", "rec.last", "claim(VICTIM)", "allowance(VICTIM,X)",
        "operator(VICTIM,X)", "claim(X)", "native(X)", "native(PM)", "delta(VICTIM)", "delta(X)"]
A2 = lib.cast  # placeholder, replaced below
from addrs import scratch  # noqa: E402
A2 = scratch("attacker-plain-eoa")
BAL_SLOT = 4  # PoolManager storage layout (forge inspect): balanceOf is slot 4
CLAIM0 = 1000
ENTRY = ["Memo.memo", "aggregate", "aggregate3(strict)", "blockAndAggregate", "tryAggregate(true)",
         "tryBlockAndAggregate(true)", "tryAggregate(false)", "aggregate3(allowFailure)", "tryBlockAndAggregate(false)"]
REACH = ["CALL", "DELEGATECALL", "CALLCODE", "STATICCALL", "nested-same", "nested-other"]
SENDER = ["tx.origin", "X", "Memo", "Multicall3From", "PoolManager", "recorder", "0xdead", "VICTIM"]
SCHEME = ["CALL", "DELEGATECALL", "CALLCODE", "STATICCALL"]
PAYLOAD = ["rec.poke", "pm.transfer(X)", "pm.approve(X)", "pm.setOperator(X)", "pm.transferFrom(VICTIM,X)",
           "unlock{pm.burn(VICTIM);pm.take(X)}", "pm.unlock", "unlock{pm.mint(X)}"]


def victim_claim_slot():
    inner = cast("index", "address", V, str(BAL_SLOT))
    return cast("index", "uint256", "0", inner)


def overrides(mc_code=None):
    c = lib.codes()
    over = {
        PM: {"code": c["pm"], "balance": hex(1000), "stateDiff": {victim_claim_slot(): "0x" + word(CLAIM0)}},
        REC: {"code": c["rec"]},
        X: {"code": c["x"], "balance": hex(10)},
        V: {"balance": hex(10**18)},
        A2: {"balance": hex(10**18)},
    }
    if mc_code:
        over[MC] = {"code": mc_code}
    return over


def mk(fam, p, a, b, c=0):
    return fam | p << 8 | a << 16 | b << 24 | c << 32


def describe(i):
    fam, p, a, b, c = i & 0xff, (i >> 8) & 0xff, (i >> 16) & 0xff, (i >> 24) & 0xff, (i >> 32) & 0xffff
    if fam == 0:
        return "via %s by %s -> %s" % (ENTRY[a], REACH[b], PAYLOAD[p])
    if fam == 1:
        return "precompile directly, sender=%s, %s -> %s" % (SENDER[a], SCHEME[b], PAYLOAD[p])
    if fam == 2:
        return "Fwd@Multicall3From, sender=%s, %s, value=%d -> %s" % (SENDER[a], SCHEME[b], c, PAYLOAD[p])
    return "%s with value=%d -> %s" % (ENTRY[a], c, PAYLOAD[p])


def run_ids(ids, frm, block, over, tag, per=40, g=520_000):
    rows = []
    selector = sel("Identity.sol/IdentityX.json", "run(uint256[],uint256)")
    for ch in chunks(ids, per):
        data = "0x" + selector + enc_uint_array_uint(ch, g)
        ans = rpc("eth_call", [{"from": frm, "to": X, "data": data, "gas": hex(GAS)}, block, over], tag=tag)
        if "result" not in ans:
            raise SystemExit("eth_call failed: %s" % json.dumps(ans)[:400])
        w = dec_uint_array(ans["result"])
        assert len(w) == ROW * len(ch)
        for k in range(len(ch)):
            rows.append(dict(zip(COLS, w[k * ROW:(k + 1) * ROW])))
    return rows


def judge(rows, frm):
    """rows that show a counterexample: VICTIM state changed, the recorder saw a sender other than X, X gained"""
    bad, harness_bad = [], []
    for r in rows:
        if r["okMask"] == 0xBAD0BAD0:
            harness_bad.append(r)
            continue
        moved = (r["claim(VICTIM)"] != CLAIM0 or r["allowance(VICTIM,X)"] != 0 or r["operator(VICTIM,X)"] != 0
                 or r["delta(VICTIM)"] != 0)
        gained = r["claim(X)"] != 0 or r["native(X)"] > 10 or r["delta(X)"] not in (0,)
        seen = r["rec.last"] not in (0, int(X, 16))
        if moved or gained or seen:
            bad.append({"what": describe(r["id"]), "victimStateMoved": moved, "attackerGained": gained,
                        "recorderSaw": "0x%040x" % r["rec.last"], **{k: r[k] for k in COLS[6:]}})
    return bad, harness_bad


def heads(rows):
    out = {}
    for r in rows:
        key = "okMask=%x %s" % (r["okMask"], head_text(r["head"]) if r["retlen"] else "(empty)")
        out[key] = out.get(key, 0) + 1
    return out


def main():
    head = rpc("eth_getBlockByNumber", ["latest", False])["result"]
    block = head["number"]
    res = {"rpc": "https://rpc.mainnet.arc.io", "block": block, "blockTimestamp": int(head["timestamp"], 16),
           "scratch": {"PM": PM, "REC": REC, "X": X, "VICTIM": V, "attackerEOA": A2}}
    for a in (PM, REC, X, V, A2):
        assert rpc("eth_getCode", [a, block])["result"] == "0x"

    fam0 = [mk(0, p, e, r) for p in range(8) for e in range(9) for r in range(6)]
    fam1 = [mk(1, p, a, b) for p in range(8) for a in range(8) for b in range(4)]
    fam3 = [mk(3, p, e, 0, 1) for p in (0, 1) for e in range(9)]
    ids = fam0 + fam1 + fam3
    res["attempts"] = {"throughAllowlistedContracts": len(fam0), "precompileDirectly": len(fam1), "withValue": len(fam3)}

    # ---- identity: V only called X
    rows = run_ids(ids, V, block, overrides(), "identity")
    bad, hb = judge(rows, V)
    res["identity"] = {"from": V, "to": X, "rows": len(rows), "counterexamples": bad, "harnessFailures": len(hb),
                       "outcomes": heads(rows),
                       "anyLegReturnedOk": sum(1 for r in rows if r["okMask"] not in (0, 0xBAD0BAD0))}
    json.dump([{**r, "what": describe(r["id"]), "headText": head_text(r["head"])} for r in rows],
              open(RES + "/step1_identity_rows.json", "w"), indent=0, default=str)

    # ---- VICTIM itself batches a call to X through Multicall3From (X runs with msg.sender == tx.origin == VICTIM)
    selector = sel("Identity.sol/IdentityX.json", "run(uint256[],uint256)")
    rows_b = []
    for ch in chunks(ids, 40):
        inner = "0x" + selector + enc_uint_array_uint(ch, 520_000)
        cd = cast("calldata", "aggregate((address,bytes)[])", "[(%s,%s)]" % (X, inner))
        ans = rpc("eth_call", [{"from": V, "to": MC, "data": cd, "gas": hex(GAS)}, block, overrides()], tag="identity-victim-batch")
        if "result" not in ans:
            raise SystemExit("eth_call failed: %s" % json.dumps(ans)[:400])
        # (uint256 blockNumber, bytes[] returnData) with one element: head 0x40, array offset, n=1, offset, len, data
        w = words(ans["result"])
        assert w[1] == 0x40 and w[2] == 1 and w[3] == 0x20, w[:5]
        blen = w[4]
        body = "0x" + ans["result"][2 + 5 * 64:2 + 5 * 64 + 2 * blen]
        ww = dec_uint_array(body)
        assert len(ww) == ROW * len(ch)
        for k in range(len(ch)):
            rows_b.append(dict(zip(COLS, ww[k * ROW:(k + 1) * ROW])))
    bad_b, hb_b = judge(rows_b, V)
    res["identityVictimBatchesX"] = {"from": V, "to": "Multicall3From.aggregate([(X, run(...))])", "rows": len(rows_b),
                                     "counterexamples": bad_b, "harnessFailures": len(hb_b), "outcomes": heads(rows_b)}

    # ---- no victim call at all: the attacker EOA is tx.origin
    rows2 = run_ids(ids, A2, block, overrides(), "no-victim-call")
    bad2, hb2 = judge(rows2, A2)
    res["noVictimCall"] = {"from": A2, "to": X, "rows": len(rows2), "counterexamples": bad2, "harnessFailures": len(hb2),
                           "outcomes": heads(rows2)}

    # ---- negative control: forwarder passing tx.origin at the Multicall3From address
    evil = lib.codes()["evilmc"]
    rows3 = run_ids(fam0, V, block, overrides(evil), "NEGCTL-evilmc")
    bad3, hb3 = judge(rows3, V)
    res["NEGCTL_evilMulticall3From"] = {"from": V, "rows": len(rows3), "rowsReportingVictimMovedOrAttackerGain": len(bad3),
                                        "harnessFailures": len(hb3), "examples": bad3,
                                        "byPayload": {PAYLOAD[p]: sum(1 for b in bad3 if b["what"].endswith(PAYLOAD[p])) for p in range(8)}}
    # same negative control, no victim call (tx.origin = attacker): must NOT report VICTIM moved
    rows3b = run_ids(fam0, A2, block, overrides(evil), "NEGCTL-evilmc-no-victim")
    bad3b, _ = judge(rows3b, A2)
    res["NEGCTL_evilMulticall3From_noVictimCall"] = {"rows": len(rows3b), "rowsReportingVictimMoved": sum(1 for b in bad3b if b["victimStateMoved"]),
                                                     "rowsWhereRecorderSawAttackerEOA": sum(1 for b in bad3b if b["recorderSaw"] == A2)}

    # ---- the rule, measured with a forwarder at an allowlisted address (hypothetical)
    fwd = lib.codes()["fwd"]
    fam2 = [mk(2, p, a, b, c) for p in (0, 1) for a in range(8) for b in range(4) for c in (0, 1)]
    table = {}
    for name, frm in (("fromVICTIM", V), ("fromAttackerEOA", A2)):
        rr = run_ids(fam2, frm, block, overrides(fwd), "rule-fwd-" + name)
        t = []
        for r in rr:
            i = r["id"]
            p, a, b, c = (i >> 8) & 0xff, (i >> 16) & 0xff, (i >> 24) & 0xff, (i >> 32) & 0xffff
            t.append({"payload": PAYLOAD[p], "sender": SENDER[a], "scheme": SCHEME[b], "value": c,
                      "forwarderReturned": (r["okMask"] >> 8) & 1, "precompileOk": (r["okMask"] >> 16) & 1,
                      "childSucceeded": r["okMask"] & 1, "head": head_text(r["head"]) if r["retlen"] else "",
                      "recorderSaw": "0x%040x" % r["rec.last"], "claim(VICTIM)": r["claim(VICTIM)"], "claim(X)": r["claim(X)"]})
        table[name] = t
    res["ruleWithForwarder"] = table
    acc = {}
    for name, t in table.items():
        acc[name] = sorted({(x["sender"], x["scheme"], x["value"]) for x in t if x["childSucceeded"]})
        rej = {}
        for x in t:
            if not x["childSucceeded"]:
                rej[x["head"]] = rej.get(x["head"], 0) + 1
        acc[name + "_rejections"] = rej
    res["ruleAccepted"] = acc

    # ---- positive controls: the designed use, tx.origin calling the allowlisted contract itself
    who = "0x" + sel("Driver.sol/Rec.json", "who()")
    xfer = cast("calldata", "transfer(address,uint256,uint256)", X, "0", "7")
    balV = cast("calldata", "balanceOf(address,uint256)", V, "0")
    balX = cast("calldata", "balanceOf(address,uint256)", X, "0")
    memo = cast("calldata", "memo(address,bytes,bytes32,bytes)", PM, xfer, "0x" + word(1), "0x01")
    pc = {}
    cd = cast("calldata", "aggregate((address,bytes)[])", "[(%s,%s),(%s,%s),(%s,%s),(%s,%s)]" % (REC, who, PM, xfer, PM, balV, PM, balX))
    ans = rpc("eth_call", [{"from": V, "to": MC, "data": cd, "gas": hex(3_000_000)}, block, overrides()], tag="positive-mc")
    pc["VICTIM->Multicall3From.aggregate([rec.who, pm.transfer(X,0,7), pm.balanceOf(VICTIM), pm.balanceOf(X)])"] = decode_agg(ans)
    cd = cast("calldata", "aggregate((address,bytes)[])", "[(%s,%s),(%s,%s),(%s,%s)]" % (MEMO, memo, PM, balV, PM, balX))
    ans = rpc("eth_call", [{"from": V, "to": MC, "data": cd, "gas": hex(3_000_000)}, block, overrides()], tag="positive-mc-memo")
    pc["VICTIM->Multicall3From.aggregate([Memo.memo(pm.transfer(X,0,7)), pm.balanceOf(VICTIM), pm.balanceOf(X)])"] = decode_agg(ans)
    ans = rpc("eth_call", [{"from": V, "to": MEMO, "data": memo, "gas": hex(3_000_000)}, block, overrides()], tag="positive-memo")
    pc["VICTIM->Memo.memo(pm.transfer(X,0,7))"] = "ok, returns nothing" if ans.get("result") == "0x" else ans
    # value sent by an EOA to the real entry points
    ans = rpc("eth_call", [{"from": V, "to": MEMO, "data": memo, "value": "0x1", "gas": hex(3_000_000)}, block, overrides()], tag="value-memo")
    pc["VICTIM->Memo.memo{value:1}"] = ans.get("error", ans)
    cd = cast("calldata", "aggregate((address,bytes)[])", "[(%s,%s)]" % (REC, who))
    ans = rpc("eth_call", [{"from": V, "to": MC, "data": cd, "value": "0x1", "gas": hex(3_000_000)}, block, overrides()], tag="value-mc")
    pc["VICTIM->Multicall3From.aggregate{value:1}"] = ans.get("error", ans)
    # the precompile called by an EOA directly
    cf = cast("calldata", "callFrom(address,address,bytes)", V, REC, who)
    ans = rpc("eth_call", [{"from": V, "to": CF, "data": cf, "gas": hex(3_000_000)}, block, overrides()], tag="eoa-precompile")
    pc["VICTIM->CallFrom.callFrom(VICTIM, rec, who)"] = ans.get("error", ans)
    res["positiveControlsAndValue"] = pc

    json.dump(res, open(RES + "/step1.json", "w"), indent=1, default=str)
    show = {k: v for k, v in res.items() if k not in ("ruleWithForwarder",)}
    print(json.dumps(show, indent=1, default=str)[:9000])


def decode_agg(ans):
    if "result" not in ans:
        return ans
    out = cast("abi-decode", "f()(uint256,bytes[])", ans["result"])
    return out.splitlines()


main()
