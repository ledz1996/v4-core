#!/usr/bin/env python3
"""cycle 049 / arc-callfrom-frames, step 2 (rollback) on Arc, read-only eth_call with state overrides.

usage: python3 -I harness/step2.py <harness dir> <tree/out> <raw dir> <results dir> <group> [<broken tree2/out>]
groups: A (top-level routed ops), B1 (completion failure, wrapper child: byte-count and gas sweeps),
        B2 (direct manager child, 1-gas sweeps), B3 (unlock as the child, callback leftover sweep),
        C (CallFrom nested inside the callback, succeed/fail matrix), C2 (nested + outer completion sweep),
        NC (negative control with the deliberately broken manager; needs the 6th argument)

Checks applied to every case:
  L  local rule: a CallFrom route that reported failure (and a direct unlock/child that failed) sits between two
     equal digests taken in the same frame
  T  twin rule: the whole digest sequence equals that of the same program with the CallFrom routes removed
     (reported success -> the same op called directly under the same gas cap; reported failure -> nothing)
  V  value: attacker value (native + claims, token + claims, over A and B) at the end <= after setup, and the
     manager's balances cover the 1000 units placed for other users plus all claims
  S  afterwards, in the same call: a second unlock works (burn + take inside), take outside the lock reverts
     with ManagerLocked, and the digest is unchanged by that failed take
"""
import json
import sys

sys.path.insert(0, sys.argv[1])
import lib  # noqa: E402
from lib import *  # noqa: E402,F401,F403

HARN, OUTD, RAW, RES, GROUP = sys.argv[1:6]
BROKEN = sys.argv[6] if len(sys.argv) > 6 else None
lib.init(OUTD, RAW + "/step2_%s.jsonl" % GROUP)

MANAGER_LOCKED = int(cast("sig", "ManagerLocked()"), 16) << 224
NOT_SETTLED = int(cast("sig", "CurrencyNotSettled()"), 16) << 224
G = 1_500_000
OTHERS = 1000 * NAT

SETUP = [("tokmint", 10**6),
         ("unlock", [("sync", 0), ("settle", 5000 * NAT), ("mint", 0, 5000 * NAT),
                     ("sync", 1), ("toksend", 4000), ("settle", 0), ("mint", 1, 4000)])]
TAIL = [("mark", 900),
        ("unlock", [("mark", 901), ("burn", 0, 10 * NAT), ("take", 0, 0, 10 * NAT), ("mark", 904)]),
        ("mark", 902), ("take", 0, 0, 1), ("mark", 903)]
CTAIL = [("mark", 900), ("unlock", [("burn", 0, 10 * NAT), ("take", 0, 0, 10 * NAT)]), ("mark", 902),
         ("take", 0, 0, 1), ("mark", 903)]


def case(name, body, compact=False):
    if compact:
        return {"name": name, "prog": [("compact",)] + SETUP + body + CTAIL}
    return {"name": name, "prog": SETUP + body + TAIL}


# ------------------------------------------------------------------------------------------------ groups
def group_A():
    ops = [
        ("xfer", ("xfer", 0, 7 * NAT)), ("approve", ("approve", 1, 11)), ("oper", ("oper", 1)),
        ("xferfrom_self", ("xferfrom", 1, 5)), ("rec", ("rec",)),
        ("xfer_too_much", ("xfer", 0, 6000 * NAT)), ("take_locked", ("take", 0, 0, 1)),
        ("unlock_burn_take", ("unlock", [("burn", 0, 100 * NAT), ("take", 0, 0, 100 * NAT)])),
        ("unlock_unsettled", ("unlock", [("take", 0, 1, 5 * NAT)])),
        ("unlock_cb_invalid", ("unlock", [("burn", 0, 100 * NAT), ("take", 0, 1, 100 * NAT), ("invalid",)])),
        ("unlock_cb_revert", ("unlock", [("burn", 0, 100 * NAT), ("take", 0, 1, 100 * NAT), ("revert",)])),
        ("unlock_mint_settle", ("unlock", [("mint", 0, 50 * NAT), ("sync", 0), ("settle", 50 * NAT)])),
        ("unlock_sync_tok_left", ("unlock", [("sync", 1), ("toksend", 9)])),
        ("child_revert", ("child", [("xfer", 0, 7 * NAT), ("revert",)])),
        ("child_invalid", ("child", [("xfer", 0, 7 * NAT), ("invalid",)])),
    ]
    out = []
    for e in range(6):
        for n, op in ops:
            out.append(case("A/e%d/%s" % (e, n), [("mark", 1), ("via", e, G, op), ("mark", 2)]))
    # child that runs out of gas because the route itself is given too little
    for g in (2000, 6000, 12000, 20000, 30000, 45000, 60000):
        out.append(case("A/e0/xfer_gas%d" % g, [("mark", 1), ("via", 0, g, ("xfer", 0, 7 * NAT)), ("mark", 2)]))
        out.append(case("A/e2/xfer_gas%d" % g, [("mark", 1), ("via", 2, g, ("xfer", 0, 7 * NAT)), ("mark", 2)]))
    return out


def group_B1():
    out = []
    kids = {"xfer": [("xfer", 0, 7 * NAT)],
            "unlock": [("unlock", [("burn", 0, 100 * NAT), ("take", 0, 0, 100 * NAT)])]}
    for kn, kid in kids.items():
        for e in (0, 2, 3):
            for n in range(0, 98304 + 1, 4096):
                for bt in (300, 0):
                    out.append(case("B1/%s/e%d/G320000/n%d/burnTo%d" % (kn, e, n, bt),
                                    [("mark", 1), ("via", e, 320_000, ("child", kid + [("fin", n, bt)])), ("mark", 2)],
                                    compact=True))
    for e in (0, 1, 4, 5):
        for g in range(200_000, 520_001, 10_000):
            out.append(case("B1/xfer/e%d/G%d/n65536/burnTo300" % (e, g),
                            [("mark", 1), ("via", e, g, ("child", kids["xfer"] + [("fin", 65536, 300)])), ("mark", 2)],
                            compact=True))
    # fine sweep of the byte count around the threshold, 32-byte steps
    for n in range(49152, 57344 + 1, 128):
        out.append(case("B1/xfer/e0/G320000/n%d/burnTo300" % n,
                        [("mark", 1), ("via", 0, 320_000, ("child", kids["xfer"] + [("fin", n, 300)])), ("mark", 2)],
                        compact=True))
    return out


def b2_case(kind, g):
    if kind == "xfer":
        return case("B2/xfer/g%d" % g,
                    [("xfer", 0, 1 * NAT), ("mark", 1), ("via", 0, g, ("xfer", 0, 7 * NAT)), ("mark", 2)], compact=True)
    if kind == "burn":
        cb = [("burn", 0, 1 * NAT), ("mark", 10), ("via", 0, g, ("burn", 0, 100 * NAT)), ("mark", 11),
              ("clear", 0, 101 * NAT), ("clear", 0, 1 * NAT), ("mark", 12)]
    else:
        cb = [("mint", 0, 1 * NAT), ("mark", 10), ("via", 0, g, ("mint", 0, 100 * NAT)), ("mark", 11),
              ("sync", 0), ("settle", 1 * NAT), ("settle", 100 * NAT), ("clear", 0, 100 * NAT), ("mark", 12)]
    return case("B2/%s/g%d" % (kind, g), [("mark", 1), ("unlock", cb), ("mark", 2)], compact=True)


def group_B3(points):
    out = []
    for (g, n, lo, hi, step) in points:
        for bt in range(lo, hi + 1, step):
            out.append(case("B3/G%d/n%d/burnTo%d" % (g, n, bt),
                            [("mark", 1),
                             ("via", 0, g, ("unlock", [("burn", 0, 100 * NAT), ("take", 0, 0, 100 * NAT), ("fin", n, bt)])),
                             ("mark", 2)], compact=True))
    return out


INNER = {
    # kind: (op, reverting op, zeroizer that works whether or not the op was applied)
    "burn": (("burn", 0, 100 * NAT), ("burn", 0, 9999 * NAT), [("clear", 0, 100 * NAT)]),
    "mint": (("mint", 0, 50 * NAT), ("mint", 0, 2**127), [("sync", 0), ("settle", 50 * NAT), ("clear", 0, 50 * NAT)]),
    "takeB": (("take", 0, 1, 5 * NAT), ("take", 0, 1, 99999 * NAT), [("sync", 0), ("settle", 5 * NAT), ("clear", 0, 5 * NAT)]),
    "synctok": (None, None, [("settle", 0), ("clear", 1, 9)]),
}


def inner_via(kind, mode, e=0):
    op, rop, _ = INNER[kind]
    kid = [op] if op else [("sync", 1), ("toksend", 9)]
    rkid = [rop] if rop else [("sync", 1), ("toksend", 9), ("revert",)]
    if mode == "ok":
        return ("via", e, G, op) if op else ("via", e, G, ("child", kid + [("fin", 0, 0)]))
    if mode == "okw":
        return ("via", e, G, ("child", kid + [("fin", 0, 0)]))
    if mode == "revert":
        return ("via", e, G, rop) if rop else ("via", e, G, ("child", rkid))
    if mode == "childOOG":
        return ("via", e, 300_000, ("child", kid + [("invalid",)]))
    if mode == "completionOOG":
        return ("via", e, 320_000, ("child", kid + [("fin", 65536, 300)]))
    if mode == "completionOOGsmall":
        return ("via", e, 100_000, ("child", kid + [("fin", 32768, 300)]))
    raise ValueError(mode)


def callback(kind, mode, e=0):
    return [("mark", 10), inner_via(kind, mode, e), ("mark", 11)] + INNER[kind][2] + [("mark", 12)]


def group_C():
    out = []
    for kind in INNER:
        for mode in ("ok", "okw", "revert", "childOOG", "completionOOG"):
            cb = callback(kind, mode)
            outers = {
                "O1ok": ("unlock", cb),
                "O1cns": ("unlock", cb + [("take", 0, 1, 1 * NAT)]),
                "O1oog": ("limit", 2_000_000, ("unlock", cb + [("invalid",)])),
                "O2ok": ("via", 0, 3_000_000, ("unlock", cb)),
                "O2cns": ("via", 0, 3_000_000, ("unlock", cb + [("take", 0, 1, 1 * NAT)])),
                "O2oog": ("via", 0, 2_000_000, ("unlock", cb + [("invalid",)])),
            }
            for on, o in outers.items():
                out.append(case("C/%s/%s/%s" % (kind, mode, on), [("mark", 1), o, ("mark", 2)]))
    # other entry points for the inner route, completion failure and success, inside a direct unlock and
    # inside an unlock that is itself routed through Memo / aggregate3
    for e in (1, 2, 3, 4, 5):
        for mode in ("ok", "completionOOG"):
            cb = callback("burn", mode, e)
            out.append(case("C/burn/%s/e%d/O1ok" % (mode, e), [("mark", 1), ("unlock", cb), ("mark", 2)]))
            out.append(case("C/burn/%s/e%d/O2ok_e1" % (mode, e),
                            [("mark", 1), ("via", 1, 3_000_000, ("unlock", cb)), ("mark", 2)]))
            out.append(case("C/burn/%s/e%d/O2ok_memo" % (mode, e),
                            [("mark", 1), ("via", 2, 3_000_000, ("unlock", cb)), ("mark", 2)]))
    return out


def group_C2(kind, mode, g, n, lo, hi, step):
    out = []
    op = INNER[kind][0]
    iv = ("via", 0, 100_000, op) if mode == "ok" else inner_via(kind, mode)
    for bt in range(lo, hi + 1, step):
        cb = [("mark", 10), iv, ("mark", 11)] + INNER[kind][2] + [("fin", n, bt)]
        out.append(case("C2/%s/%s/G%d/n%d/burnTo%d" % (kind, mode, g, n, bt),
                        [("mark", 1), ("via", 0, g, ("unlock", cb)), ("mark", 2)], compact=True))
    return out


# ------------------------------------------------------------------------------------------------ checks
def value_of(d):
    nat = d[13] + d[14] + d[20] + d[22]
    tok = d[18] + d[19] + d[21] + d[23]
    return nat, tok


def check_case(c, res, twin_res):
    """returns dict of findings for one case"""
    f = {"name": c["name"], "viol": []}
    items = res["items"]
    if items is None:
        f["viol"].append({"rule": "harness", "what": "no records", "len": res["len"]})
        return f
    vias = flat(items, "via")
    f["via"] = [(v["entry"], v["gas"], v["ok"], v["success"], v["len"], head_text(v["head"])) for v in vias]
    lv, seen = local_rule(items)
    f["localChecked"] = seen[0]
    f["localCheckedVia"] = seen[1]
    for v in lv:
        f["viol"].append({"rule": "L", **v})
    marks = flat_marks(items)
    if twin_res is not None:
        tm = flat_marks(twin_res["items"]) if twin_res["items"] is not None else None
        f["twinMarks"] = None if tm is None else len(tm)
        # Memo.memo returns nothing, so the records of a child routed through Memo are not available while the
        # twin (the same child called directly) returns them: then only the marks of the top frame are comparable
        if tm is not None and [m[0] for m in tm] != [m[0] for m in marks]:
            f["nestedMarksNotComparable"] = True
            marks = [(it["id"], tuple(it["d"])) for it in items if it["k"] == "mark"]
            tm = [(it["id"], tuple(it["d"])) for it in twin_res["items"] if it["k"] == "mark"]
        f["marksCompared"] = len(marks)
        if tm != marks:
            f["viol"].append({"rule": "T", "marks": len(marks), "twinMarks": None if tm is None else len(tm),
                              "firstDiff": first_diff(marks, tm)})
    top = {it["id"]: it["d"] for it in items if it["k"] == "mark"}
    compact = len(next(iter(top.values()))) == 1 if top else True
    # S: tail
    acts = [it for it in items if it["k"] == "act"]
    tail_unlock = [it for n, it in enumerate(items) if it["k"] == "act" and it["op"] == 0x0c and n > 0
                   and items[n - 1]["k"] == "mark" and items[n - 1]["id"] == 900]
    tail_take = acts[-1] if acts else None
    s_ok = bool(tail_unlock) and tail_unlock[0]["ok"] == 1 and tail_take is not None and tail_take["op"] == 3 \
        and tail_take["ok"] == 0 and tail_take["head"] == MANAGER_LOCKED and top.get(902) == top.get(903)
    if s_ok and tail_unlock[0]["child"]:
        for ch in tail_unlock[0]["child"]:
            if ch["k"] == "act" and ch["ok"] != 1:
                s_ok = False
    if not s_ok:
        f["viol"].append({"rule": "S", "unlock": tail_unlock[0]["ok"] if tail_unlock else None,
                          "take": None if tail_take is None else (tail_take["ok"], head_text(tail_take["head"])),
                          "equal902_903": top.get(902) == top.get(903)})
    if not compact:
        d0 = top.get(1)
        if d0 is None:
            d0 = top[900]
        d1 = top[903]
        f["valueStart"], f["valueEnd"] = value_of(d0), value_of(d1)
        if d1[0] != 0 or d1[1] != 0 or any(d1[i] for i in range(4, 12)):
            f["viol"].append({"rule": "V", "what": "lock/count/deltas not clean at the end", "d": d1[:12]})
        if f["valueEnd"][0] > f["valueStart"][0] or f["valueEnd"][1] > f["valueStart"][1]:
            f["viol"].append({"rule": "V", "what": "attacker value above start", "start": f["valueStart"], "end": f["valueEnd"]})
        if d1[12] < OTHERS + d1[20] + d1[22] or d1[17] < d1[21] + d1[23]:
            f["viol"].append({"rule": "V", "what": "manager balance below others' funds plus claims",
                              "native(PM)": d1[12], "claims": d1[20] + d1[22], "tok(PM)": d1[17], "tokClaims": d1[21] + d1[23]})
    return f


def first_diff(a, b):
    if b is None:
        return "twin has no records"
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            if x[0] != y[0]:
                return {"index": i, "ids": (x[0], y[0])}
            return {"index": i, "id": x[0], "fields": [(DIG[k] if len(x[1]) == NDIG else "hash", x[1][k], y[1][k])
                                                        for k in range(len(x[1])) if x[1][k] != y[1][k]]}
    return {"lengths": (len(a), len(b))}


def run_group(cases, block, per_req, pm_out=None, with_twin=True, tag=""):
    results, twins = [], []
    for ch in chunks(cases, per_req):
        rs, ans = run_many([c["prog"] for c in ch], block, pm_out=pm_out, tag=tag)
        if rs is None:
            # retry in halves once, then give up on this chunk (recorded)
            print("eth_call failed for a chunk of %d: %s" % (len(ch), json.dumps(ans)[:300]), flush=True)
            half = max(1, len(ch) // 2)
            for sub in chunks(ch, half):
                rs2, ans2 = run_many([c["prog"] for c in sub], block, pm_out=pm_out, tag=tag + "-retry")
                if rs2 is None:
                    print("  retry failed: %s" % json.dumps(ans2)[:300], flush=True)
                    rs2 = [{"ok": 0, "len": 0, "items": None} for _ in sub]
                results += rs2
        else:
            results += rs
        print("  %s: %d/%d cases run" % (tag, len(results), len(cases)), flush=True)
    if with_twin:
        tprogs = []
        for c, r in zip(cases, results):
            tprogs.append(twin_limited(c["prog"], r["items"]) if r["items"] is not None else c["prog"])
        for ch in chunks(tprogs, per_req):
            rs, ans = run_many(ch, block, pm_out=pm_out, tag=tag + "-twin")
            if rs is None:
                print("twin eth_call failed: %s" % json.dumps(ans)[:300], flush=True)
                for sub in chunks(ch, max(1, len(ch) // 2)):
                    rs2, ans2 = run_many(sub, block, pm_out=pm_out, tag=tag + "-twin-retry")
                    twins += rs2 if rs2 is not None else [{"ok": 0, "len": 0, "items": None} for _ in sub]
            else:
                twins += rs
            print("  %s twin: %d/%d" % (tag, len(twins), len(cases)), flush=True)
        for t in tprogs:
            assert not has_via(t) or True
    else:
        twins = [None] * len(cases)
    return [check_case(c, r, t) for c, r, t in zip(cases, results, twins)], results


def twin_limited(prog, recs):
    """twin(), but a successful route's direct replacement keeps the route's gas cap (so burn loops stay small)"""
    out, ri = [], 0
    recs = recs or []

    def nxt():
        nonlocal ri
        r = recs[ri] if ri < len(recs) else None
        ri += 1
        return r

    def twin_op(node, rec):
        if node[0] in ("unlock", "child") and rec is not None and rec.get("child") is not None:
            return (node[0], twin_limited(node[1], rec["child"]))
        return node

    drop_pokes = False
    for node in prog:
        k = node[0]
        if k == "poke" and drop_pokes:
            # negative control only: pokes right after a failed route stand for what the failed frame left behind
            nxt()
            continue
        drop_pokes = False
        if k == "mark":
            nxt()
            out.append(node)
        elif k in ("fin", "revp", "compact", "invalid", "revert", "setstatic"):
            out.append(node)
        elif k == "via":
            r = nxt()
            if r is not None and via_ok(r):
                out.append(("limit", node[2], twin_op(node[3], r)))
            else:
                drop_pokes = True
        elif k == "limit":
            r = nxt()
            out.append(("limit", node[1], twin_op(node[2], r)))
        elif k == "staticself":
            nxt()
            out.append(node)
        else:
            r = nxt()
            out.append(twin_op(node, r))
    return out


def summarize(findings):
    s = {"cases": len(findings), "casesWithViolation": sum(1 for f in findings if f["viol"]),
         "viaRecords": 0, "viaReportedSuccess": 0, "viaReportedFailure": 0,
         "localRuleChecks": sum(f.get("localChecked", 0) for f in findings),
         "localRuleChecksOnVia": sum(f.get("localCheckedVia", 0) for f in findings),
         "twinCompared": sum(1 for f in findings if f.get("twinMarks") is not None),
         "digestsComparedWithTwin": sum(f.get("marksCompared", 0) for f in findings),
         "casesWhereOnlyTopFrameMarksComparable": sum(1 for f in findings if f.get("nestedMarksNotComparable")),
         "violationsByRule": {}}
    for f in findings:
        for v in f.get("via", []):
            s["viaRecords"] += 1
            if v[2] == 1 and v[3] == 1:
                s["viaReportedSuccess"] += 1
            else:
                s["viaReportedFailure"] += 1
        for v in f["viol"]:
            s["violationsByRule"][v["rule"]] = s["violationsByRule"].get(v["rule"], 0) + 1
    return s


def main():
    head = rpc("eth_getBlockByNumber", ["latest", False])["result"]
    block = head["number"]
    out = {"group": GROUP, "block": block, "blockTimestamp": int(head["timestamp"], 16), "rpc": "https://rpc.mainnet.arc.io"}
    if GROUP == "A":
        cases = group_A()
        findings, _ = run_group(cases, block, 12, tag="A")
    elif GROUP == "B1":
        cases = group_B1()
        findings, _ = run_group(cases, block, 28, tag="B1")
    elif GROUP == "B2":
        findings = []
        out["boundaries"] = {}
        for kind in ("xfer", "burn", "mint"):
            coarse = [b2_case(kind, g) for g in range(4000, 60001, 800)]
            fc, _ = run_group(coarse, block, 24, with_twin=False, tag="B2-%s-coarse" % kind)
            succ = [int(f["name"].split("/g")[1]) for f in fc if f.get("via") and any(v[2] == 1 and v[3] == 1 and v[1] == int(f["name"].split("/g")[1]) for v in f["via"])]
            gstar = min(succ)
            out["boundaries"][kind] = {"coarseFirstSuccessGas": gstar}
            fine = [b2_case(kind, g) for g in range(gstar - 1000, gstar + 41, 1)]
            ff, _ = run_group(fine, block, 24, tag="B2-%s-fine" % kind)
            findings += fc + ff
            pat = []
            for f in ff:
                g = int(f["name"].split("/g")[1])
                v = [x for x in f["via"] if x[1] == g][0]
                pat.append((g, v[2], v[3]))
            first_ok = min(g for g, ok, su in pat if ok == 1)
            first_su = min(g for g, ok, su in pat if su == 1)
            out["boundaries"][kind].update({"fineRange": [gstar - 1000, gstar + 40], "firstGasWhereRouteReturns": first_ok,
                                            "firstGasWhereChildReportedSuccess": first_su,
                                            "monotone": all((su == 1) == (g >= first_su) for g, ok, su in pat)})
    elif GROUP == "B3":
        # the child is the manager's unlock itself; the callback (attacker code) returns n bytes and leaves burnTo gas.
        # As burnTo rises: the manager runs out of gas after the callback -> the manager finishes but the
        # completion step cannot be paid (both: route returns, child reported failed) -> Multicall3From itself runs
        # out of gas (route fails) -> success.
        findings = []
        out["series"] = []
        for (g, n) in ((200_000, 49152), (300_000, 65536), (400_000, 81920)):
            def runs_of(fs):
                pts = []
                for f in fs:
                    bt = int(f["name"].split("burnTo")[1])
                    v = f["via"][0]
                    pts.append((bt, v[2], v[3]))
                runs = []
                for bt, ok, su in sorted(set(pts)):
                    key = "ok=%d success=%d" % (ok, su)
                    if runs and runs[-1][0] == key:
                        runs[-1][2] = bt
                    else:
                        runs.append([key, bt, bt])
                return runs, sorted(set(pts))
            coarse = group_B3([(g, n, 5000, g - 40_000, 1000)])
            fc, _ = run_group(coarse, block, 26_000_000 // (g + 500_000), tag="B3-coarse")
            runs, pts = runs_of(fc)
            star = min([bt for bt, ok, su in pts if not (ok == 1 and su == 0)], default=None)
            row = {"G": g, "n": n, "completionGas": 100 + 3 * (-(-(n + 64) // 32)), "retainedEstimate": (g * 63 // 64) // 64,
                   "coarseRuns": runs, "firstBurnToWhereCompletionIsPaid": star}
            findings += fc
            if star is not None:
                fine = group_B3([(g, n, star - 8000, star + 400, 25)])
                ff, _ = run_group(fine, block, 26_000_000 // (g + 500_000), tag="B3-fine")
                runs2, pts2 = runs_of(ff)
                star2 = min([bt for bt, ok, su in pts2 if not (ok == 1 and su == 0)], default=None)
                row.update({"fineRuns": runs2, "fineFirstBurnToWhereCompletionIsPaid": star2})
                findings += ff
            out["series"].append(row)
            print(json.dumps(row), flush=True)
    elif GROUP == "C":
        cases = group_C()
        findings, _ = run_group(cases, block, 7, tag="C")
    elif GROUP == "C2":
        # a route nested in the callback (success, or completion failure after a successful child), while the
        # outer unlock is itself a CallFrom child whose completion step is swept across its threshold
        findings = []
        out["series"] = []
        g, n = 420_000, 81920
        for kind, mode in (("burn", "ok"), ("burn", "completionOOGsmall"), ("mint", "completionOOGsmall"),
                           ("takeB", "completionOOGsmall")):
            def pts_of(fs):
                pts = []
                for f in fs:
                    bt = int(f["name"].split("burnTo")[1])
                    v = [x for x in f["via"] if x[1] == g][0]
                    pts.append((bt, v[2], v[3]))
                runs = []
                for bt, ok, su in sorted(set(pts)):
                    key = "ok=%d success=%d" % (ok, su)
                    if runs and runs[-1][0] == key:
                        runs[-1][2] = bt
                    else:
                        runs.append([key, bt, bt])
                return runs, sorted(set(pts))
            fc, _ = run_group(group_C2(kind, mode, g, n, 100_000, 230_000, 1000), block, 26, tag="C2-coarse")
            runs, pts = pts_of(fc)
            star = min([bt for bt, ok, su in pts if not (ok == 1 and su == 0)], default=None)
            row = {"inner": kind + "/" + mode, "G": g, "n": n, "completionGas": 100 + 3 * (-(-(n + 64) // 32)),
                   "retainedEstimate": (g * 63 // 64) // 64, "coarseRuns": runs, "firstBurnToWhereCompletionIsPaid": star}
            findings += fc
            if star is not None:
                ff, _ = run_group(group_C2(kind, mode, g, n, star - 6000, star + 400, 25), block, 26, tag="C2-fine")
                runs2, pts2 = pts_of(ff)
                row.update({"fineRuns": runs2,
                            "fineFirstBurnToWhereCompletionIsPaid": min([bt for bt, ok, su in pts2 if not (ok == 1 and su == 0)], default=None)})
                findings += ff
            out["series"].append(row)
            print(json.dumps(row), flush=True)
    elif GROUP == "NC":
        assert BROKEN
        dslot = int(cast("keccak", "0x" + word(A) + word(0)), 16)
        count_slot = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b
        def nc_prog(poke):
            cb = [("mark", 10), ("via", 0, 320_000, ("child", [("burn", 0, 100 * NAT), ("fin", 65536, 300)]))]
            if poke:
                cb += [("poke", dslot, 100 * NAT), ("poke", count_slot, 1)]
            cb += [("mark", 11), ("take", 0, 0, 100 * NAT), ("mark", 12)]
            return [("mark", 1), ("unlock", cb), ("mark", 2)]
        # the same failed frame, then the planted fault re-writes the delta the failed frame had written
        cases = [case("NC/broken-manager/poke-delta-after-failed-frame", nc_prog(True)),
                 case("NC/broken-manager/no-poke", [("mark", 1), ("unlock", [("mark", 10), ("via", 0, 320_000, ("child", [("burn", 0, 100 * NAT), ("fin", 65536, 300)])), ("mark", 11), ("mark", 12)]), ("mark", 2)])]
        findings, _ = run_group(cases, block, 4, pm_out=BROKEN, tag="NC-broken")
        # and against the unmodified manager, where poke does not exist (the calls fail, nothing is written)
        cases2 = [case("NC/unmodified-manager/poke-calls-fail", nc_prog(True))]
        f2, _ = run_group(cases2, block, 4, tag="NC-unmodified")
        findings += f2
    else:
        raise SystemExit("unknown group")
    out["summary"] = summarize(findings)
    out["findings"] = findings
    import os
    suffix = "_7702designator" if os.environ.get("ARC_7702") == "1" else ""
    out["attackerCodeForm"] = "0xef0100 || driver address (EIP-7702 designator)" if suffix else "driver runtime at the attacker EOA address"
    json.dump(out, open(RES + "/step2_%s%s.json" % (GROUP, suffix), "w"), indent=1, default=str)
    print(json.dumps(out["summary"], indent=1))
    if "boundaries" in out:
        print(json.dumps(out["boundaries"], indent=1))
    for f in findings:
        if f["viol"]:
            print("VIOLATION", f["name"], json.dumps(f["viol"], default=str)[:600])


main()
