#!/usr/bin/env python3
"""cycle 051 / arc-callfrom-transient-rollback: independent judge (cycle 050 judge.py, read in full, plus rules C, N, W', P).

cycle 051 additions (files written by harness/series.py or harness/nc.py, which carry "region" per case):
  C  (every case and its twin) the S3 unlock directly after mark 2 returns ok, holds exactly one settletake record
     (op 0x11) with ok=1, and its settle credit is 0
  W' region "window": the route under test equals the file's window signature Wsig (ok, success, cost, len) and has
     no child records
  P  region "parentOOG": route ok=0, cost > G, no child records
  N  region "success" (non-vacuity): route ok=1 success=1; for shape S1 mark 2 shows syncedCurrency = T and
     reserves = R - a and the twin agrees; C still holds (credit 0)

cycle 050 header follows.

Does not import step2.py, clib.py or window.py. Re-parses the raw record words stored in results/window_*.json (and
any other file given) with its own parser and recomputes four rules from the stored full digests:

  L  every failed route (VIA not ok=1/success=1) and every failed direct unlock/child sits between two marks of the
     same frame (pm.poke calls right after it count as part of the failed frame) whose 29-field digests are equal
  T  the case's full mark sequence (all frames, in order, id and all 29 fields) equals the twin's
  V  at mark 903: lock = 0, nonzero-delta count = 0, all eight deltas = 0; attacker value (native + native claims +
     face claims x 1e12 of A and B; token + token claims of A and B) at 903 <= at mark 1; face(A) == native(A)/1e12 at
     both marks; manager native >= 1000 units of other users + native claims; manager token >= token claims
  W  (window cases only) the route under test reported ok=1, success=0, its child records are absent and its cost
     equals the window plateau cost stored for the series
  S  tail: the unlock after mark 900 returns ok and every act inside it is ok; the last act is take() with ok=0 and
     revert head ManagerLocked(); digests 902 and 903 are equal

usage: python3 -I harness/judge.py <result json> [...]   -> prints a verdict per file, exits 1 on any violation
"""
import json
import sys

TM, TA, TV, TB, TE = 0xD16E5700000001, 0xAC7000000000002, 0x71A000000000003, 0xBE6000000000004, 0xE2D000000000005
N = 29
FIELDS = ["lock", "count", "syncedCurrency", "reserves", "delta(A,native)", "delta(A,tok)", "delta(A,face)",
          "delta(B,native)", "delta(B,tok)", "delta(MC,native)", "delta(Memo,native)", "delta(MC,tok)",
          "native(PM)", "native(A)", "native(B)", "face(PM)", "face(A)", "tok(PM)", "tok(A)", "tok(B)",
          "claim(A,native)", "claim(A,tok)", "claim(B,native)", "claim(B,tok)", "allowance(A,B,tok)",
          "operator(A,B)", "rec.n", "rec.last", "claim(A,face)"]
MANAGER_LOCKED = 0x54E3CA0D << 224  # cast sig "ManagerLocked()"
UNIT = 10**12
OTHERS = 1000 * UNIT


def frame(w, i):
    out = []
    while i < len(w):
        t = w[i]
        if t == TE:
            return out, i + 1
        if t == TM:
            out.append(("M", w[i + 1], tuple(w[i + 2:i + 2 + N])))
            i += 2 + N
        elif t == TA:
            node = {"t": "A", "op": w[i + 1], "ok": w[i + 2], "head": w[i + 3], "sub": None}
            i += 4
            if i < len(w) and w[i] == TB:
                node["sub"], i = frame(w, i + 1)
            out.append(node)
        elif t == TV:
            node = {"t": "V", "entry": w[i + 1], "cap": w[i + 2], "ok": w[i + 3], "success": w[i + 4],
                    "len": w[i + 5], "head": w[i + 6], "cost": w[i + 7], "sub": None}
            i += 8
            if i < len(w) and w[i] == TB:
                node["sub"], i = frame(w, i + 1)
            out.append(node)
        else:
            raise ValueError("bad word %x at %d" % (t, i))
    return out, i


def decode(raw):
    if raw is None:
        return None
    w = [int(x, 16) for x in raw]
    f, i = frame(w, 0)
    if i != len(w):
        raise ValueError("trailing words")
    return f


def is_mark(x):
    return isinstance(x, tuple) and x[0] == "M"


def marks(f, acc=None):
    acc = [] if acc is None else acc
    for x in f:
        if is_mark(x):
            acc.append((x[1], x[2]))
        elif x["sub"]:
            marks(x["sub"], acc)
    return acc


def rule_L(f, path="", viol=None, n=None):
    viol = [] if viol is None else viol
    n = [0] if n is None else n
    for k, x in enumerate(f):
        if is_mark(x):
            continue
        failed = (x["t"] == "V" and not (x["ok"] == 1 and x["success"] == 1)) or \
                 (x["t"] == "A" and x["op"] in (0x0C, 0x0F) and x["ok"] == 0)
        if failed:
            j = k + 1
            while j < len(f) and not is_mark(f[j]) and f[j]["t"] == "A" and f[j]["op"] == 0x0E:
                j += 1
            if k > 0 and is_mark(f[k - 1]) and j < len(f) and is_mark(f[j]):
                n[0] += 1
                a, b = f[k - 1][2], f[j][2]
                if a != b:
                    viol.append({"rule": "L", "at": "%s/%d" % (path, k), "between": (f[k - 1][1], f[j][1]),
                                 "fields": [(FIELDS[q], a[q], b[q]) for q in range(N) if a[q] != b[q]]})
        if x["sub"]:
            rule_L(x["sub"], "%s/%d" % (path, k), viol, n)
    return viol, n[0]


def rule_T(f, tf):
    if tf is None:
        return [{"rule": "T", "what": "twin has no records"}], 0
    a, b = marks(f), marks(tf)
    if [m[0] for m in a] != [m[0] for m in b]:
        return [{"rule": "T", "what": "mark ids differ", "case": [m[0] for m in a], "twin": [m[0] for m in b]}], 0
    v = []
    for (ida, da), (_, db) in zip(a, b):
        if da != db:
            v.append({"rule": "T", "mark": ida, "fields": [(FIELDS[q], da[q], db[q]) for q in range(N) if da[q] != db[q]]})
    return v, len(a)


def value(d):
    """(native incl. native claims and face claims scaled to 18 decimals, token incl. token claims); face(A) is the
    6-decimal ERC-20 view of native(A) on Arc and is checked as a mirror, not added"""
    return (d[13] + d[14] + d[20] + d[22] + d[28] * UNIT, d[18] + d[19] + d[21] + d[23])


def rule_V(f):
    top = {x[1]: x[2] for x in f if is_mark(x)}
    if 1 not in top or 903 not in top:
        return [{"rule": "V", "what": "start or end mark missing"}], None
    s, e = top[1], top[903]
    v = []
    if e[0] or e[1] or any(e[q] for q in range(4, 12)):
        v.append({"rule": "V", "what": "lock/count/deltas not clean at end",
                  "fields": [(FIELDS[q], e[q]) for q in [0, 1] + list(range(4, 12)) if e[q]]})
    vs, ve = value(s), value(e)
    for name, x in (("start", s), ("end", e)):
        if x[16] != x[13] // UNIT:
            v.append({"rule": "V", "what": "face(A) is not native(A)/1e12 at %s" % name, "face": x[16], "native": x[13]})
    for name, a, b in zip(("native", "token"), vs, ve):
        if b > a:
            v.append({"rule": "V", "what": "attacker %s value above start" % name, "start": a, "end": b})
    if e[12] < OTHERS + e[20] + e[22] or e[17] < e[21] + e[23]:
        v.append({"rule": "V", "what": "manager balance below others' funds plus claims",
                  "native(PM)": e[12], "nativeClaims": e[20] + e[22], "tok(PM)": e[17], "tokClaims": e[21] + e[23]})
    return v, {"start": vs, "end": ve}


def rule_S(f):
    k900 = [k for k, x in enumerate(f) if is_mark(x) and x[1] == 900]
    acts = [x for x in f if not is_mark(x) and x["t"] == "A"]
    top = {x[1]: x[2] for x in f if is_mark(x)}
    ok = bool(k900) and k900[0] + 1 < len(f) and not is_mark(f[k900[0] + 1])
    if ok:
        u = f[k900[0] + 1]
        ok = u["t"] == "A" and u["op"] == 0x0C and u["ok"] == 1 and u["sub"] is not None and \
            all(is_mark(c) or c["ok"] == 1 for c in u["sub"])
    last = acts[-1] if acts else None
    ok = ok and last is not None and last["op"] == 3 and last["ok"] == 0 and last["head"] == MANAGER_LOCKED
    ok = ok and 902 in top and top.get(902) == top.get(903)
    return [] if ok else [{"rule": "S", "what": "second unlock / locked take / 902==903 failed"}]


def rule_W(f, c, plateau, cap):
    vs = [x for x in f if not is_mark(x) and x["t"] == "V" and x["cap"] == cap]
    if len(vs) != 1:
        return [{"rule": "W", "what": "route under test not found"}]
    x = vs[0]
    v = []
    if not (x["ok"] == 1 and x["success"] == 0):
        v.append({"rule": "W", "what": "route not ok=1/success=0", "ok": x["ok"], "success": x["success"]})
    if x["sub"] is not None or x["len"] != 0:
        v.append({"rule": "W", "what": "child records present after a failed route", "len": x["len"]})
    if plateau is not None and x["cost"] != plateau:
        v.append({"rule": "W", "what": "route cost off the completion-OOG plateau", "cost": x["cost"], "plateau": plateau})
    return v


def s3_unlock(f):
    k2 = [k for k, x in enumerate(f) if is_mark(x) and x[1] == 2]
    if not k2 or k2[0] + 1 >= len(f) or is_mark(f[k2[0] + 1]):
        return None
    u = f[k2[0] + 1]
    return u if (u["t"] == "A" and u["op"] == 0x0C) else None


def rule_C(f):
    u = s3_unlock(f)
    if u is None or u["ok"] != 1 or u["sub"] is None:
        return [{"rule": "C", "what": "S3 unlock missing or failed"}], None
    st = [x for x in u["sub"] if not is_mark(x) and x["t"] == "A" and x["op"] == 0x11]
    if len(st) != 1 or st[0]["ok"] != 1:
        return [{"rule": "C", "what": "S3 settletake missing or failed"}], None
    if st[0]["head"] != 0:
        return [{"rule": "C", "what": "S3 settle credited the attacker", "credit": st[0]["head"]}], st[0]["head"]
    return [], 0


def rule_Wp(f, sig, cap, entry):
    vs = [x for x in f if not is_mark(x) and x["t"] == "V" and x["cap"] == cap and x["entry"] == entry]
    if len(vs) != 1:
        return [{"rule": "W'", "what": "route under test not found"}]
    x = vs[0]
    got = [x["ok"], x["success"], x["cost"], x["len"]]
    v = []
    if sig is not None and got != list(sig):
        v.append({"rule": "W'", "what": "route off the window signature", "got": got, "sig": sig})
    if x["sub"] is not None:
        v.append({"rule": "W'", "what": "child records present after a failed route"})
    return v


def route_of(f, cap, entry):
    vs = [x for x in f if not is_mark(x) and x["t"] == "V" and x["cap"] == cap and x["entry"] == entry]
    return vs[0] if len(vs) == 1 else None


def rule_P(f, cap, entry):
    x = route_of(f, cap, entry)
    if x is None or not (x["ok"] == 0 and x["len"] == 0 and x["cost"] > cap and x["sub"] is None):
        return [{"rule": "P", "what": "route is not a parent-OOG revert", "route": None if x is None else
                 [x["ok"], x["success"], x["cost"], x["len"]]}]
    return []


def rule_N(f, tf, shape, tok, R, a):
    x = None
    for y in f:
        if not is_mark(y) and y["t"] == "V":
            x = y
            break
    v = []
    if x is None or not (x["ok"] == 1 and x["success"] == 1):
        return [{"rule": "N", "what": "route did not succeed"}]
    if shape == "S1":
        for side, g in (("case", f), ("twin", tf)):
            top = {y[1]: y[2] for y in (g or []) if is_mark(y)}
            d = top.get(2)
            if d is None or d[2] != tok or d[3] != R - a:
                v.append({"rule": "N", "side": side, "what": "after a successful S1 route mark 2 must show synced T "
                          "and reserves R-a", "synced": None if d is None else d[2], "reserves": None if d is None else d[3]})
    return v


def judge_file(fn):
    d = json.load(open(fn))
    plateau = d.get("upperPlateauGasAfter")
    cap = d.get("G")
    rep = {"file": fn, "series": d.get("series"), "cases": 0, "windowCases": 0, "edgeCases": 0, "Lchecks": 0,
           "marksCompared": 0, "fieldsCompared": 0, "violations": []}
    worst = None
    for c in d.get("stored", []):
        f = decode(c["case"]["raw"])
        tf = decode(c["twin"]["raw"])
        rep["cases"] += 1
        rep["windowCases" if c["inWindow"] else "edgeCases"] += 1
        viol = []
        lv, nl = rule_L(f)
        viol += lv
        rep["Lchecks"] += nl
        tv, nm = rule_T(f, tf)
        viol += tv
        rep["marksCompared"] += nm
        rep["fieldsCompared"] += nm * N
        vv, val = rule_V(f)
        viol += vv
        viol += rule_S(f)
        region = c.get("region")
        if region is None and c["inWindow"]:
            viol += rule_W(f, c, plateau, cap)
        if region is not None or d.get("ruleC"):
            cv, credit = rule_C(f)
            viol += cv
            if tf is not None:
                viol += [dict(x, side="twin") for x in rule_C(tf)[0]]
            rep["Cchecks"] = rep.get("Cchecks", 0) + 1
            if credit is not None:
                rep["maxS3credit"] = max(rep.get("maxS3credit", 0), credit)
        if region == "window":
            viol += rule_Wp(f, d.get("Wsig"), cap, d.get("entry"))
        elif region == "parentOOG":
            viol += rule_P(f, cap, d.get("entry"))
        elif region == "success":
            viol += rule_N(f, tf, d.get("shape"), int(d["tok"], 16), d["R"], d["a"])
        if region is not None:
            rep.setdefault("regions", {})
            rep["regions"][region] = rep["regions"].get(region, 0) + 1
        if tf is not None:
            viol += [dict(x, side="twin") for x in rule_S(tf)]
        if val:
            dv = tuple(e - s for s, e in zip(val["start"], val["end"]))
            worst = dv if worst is None else tuple(max(a, b) for a, b in zip(worst, dv))
        if viol:
            rep["violations"].append({"name": c["name"], "viol": viol})
    rep["maxValueDelta(native,token)"] = worst
    return rep


def main():
    bad = 0
    out = []
    for fn in sys.argv[1:]:
        r = judge_file(fn)
        out.append(r)
        bad += len(r["violations"])
        print(json.dumps({k: v for k, v in r.items() if k != "violations"}, default=str))
        for v in r["violations"][:5]:
            print("  VIOLATION", json.dumps(v, default=str)[:700])
        if len(r["violations"]) > 5:
            print("  ... %d cases with violations" % len(r["violations"]))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
