#!/usr/bin/env python3
"""cycle 049 / arc-callfrom-frames, step 3 (static context) on Arc. Read-only eth_call with state overrides.

usage: python3 -I harness/step3.py <harness dir> <tree/out> <raw dir> <results dir>

The attacker EOA with code (ATT) is used as a "currency": pm.sync(ATT) makes the PoolManager STATICCALL
ATT.balanceOf(pm). Inside that static frame ATT calls Multicall3From / Memo itself (msg.sender == tx.origin, the
one sender CallFrom accepts), so the only thing between the attacker and a state change inside the manager's
STATICCALL is the node's static check. The outcome bits come back as the "balance" the manager stores as synced
reserves. The same routes outside the static frame are the control.
"""
import json
import sys

sys.path.insert(0, sys.argv[1])
import lib  # noqa: E402
from lib import *  # noqa: E402,F401,F403

HARN, OUTD, RAW, RES = sys.argv[1:5]
lib.init(OUTD, RAW + "/step3.jsonl")
SETUP = [("tokmint", 10**6),
         ("unlock", [("sync", 0), ("settle", 5000 * NAT), ("mint", 0, 5000 * NAT),
                     ("sync", 1), ("toksend", 4000), ("settle", 0), ("mint", 1, 4000)])]
TAIL = [("mark", 900),
        ("unlock", [("mark", 901), ("burn", 0, 10 * NAT), ("take", 0, 0, 10 * NAT), ("mark", 904)]),
        ("mark", 902), ("take", 0, 0, 1), ("mark", 903)]
GV = 150_000
SP = [("limit", 60_000, ("rec",)), ("via", 0, GV, ("rec",)), ("via", 2, GV, ("rec",)), ("via", 0, GV, ("xfer", 0, 7 * NAT)),
      ("via", 1, GV, ("approve", 1, 11)), ("via", 5, GV, ("oper", 1)), ("via", 3, GV, ("rec",)), ("via", 4, GV, ("rec",))]
SP2 = [("via", 0, GV, ("take", 0, 1, 5 * NAT)), ("via", 0, GV, ("mint", 0, 50 * NAT)),
       ("via", 0, GV, ("burn", 0, 100 * NAT)), ("via", 0, GV, ("xfer", 0, 7 * NAT)), ("via", 2, GV, ("take", 0, 1, 5 * NAT))]


def unpack(v):
    assert v >> 232 == 0x57A71C, hex(v)
    cnt = v & 0xff
    bits = (v >> 8) & ((1 << 200) - 1)
    return cnt, bits


def expect_bits(sp, in_static):
    """bit layout produced by Driver.balanceOf: ACT -> ok ; VIA -> ok, success"""
    out, bit = 0, 0
    for node in sp:
        if node[0] == "via":
            strict = node[1] in (2, 3, 4)
            if in_static:
                ok, su = (0, 0) if strict else (1, 0)
            else:
                ok, su = 1, 1
            out |= ok << bit | su << (bit + 1)
            bit += 2
        else:
            out |= (0 if in_static else 1) << bit
            bit += 1
    return out


def diff(a, b):
    return {DIG[i]: (a[i], b[i]) for i in range(NDIG) if a[i] != b[i]}


def main():
    head = rpc("eth_getBlockByNumber", ["latest", False])["result"]
    block = head["number"]
    res = {"rpc": "https://rpc.mainnet.arc.io", "block": block, "viol": []}
    progs = {
        "S1_sync_static": SETUP + [("setstatic", SP), ("mark", 1), ("sync", 3), ("mark", 2), ("sync", 0), ("mark", 3)] + TAIL,
        "S2_settle_static_unlocked": SETUP + [("setstatic", SP2), ("mark", 1),
                                              ("unlock", [("sync", 3), ("mark", 10), ("settle", 0), ("mark", 11), ("sync", 0), ("mark", 12)]),
                                              ("mark", 2)] + TAIL,
        "S3_staticcall_self": SETUP + [("mark", 1), ("staticself", 2_000_000, SP + SP2), ("mark", 2)] + TAIL,
        "CTL_same_routes_not_static": SETUP + [("mark", 1), ("child", SP + [("fin", 0, 0)]), ("mark", 2)] + TAIL,
        "CTL_same_routes_not_static_unlocked": SETUP + [("mark", 1),
                                                        ("unlock", [("mark", 10)] + SP2[:3] + [("mark", 11), ("sync", 0), ("settle", 55 * NAT), ("clear", 0, 100 * NAT), ("mark", 12)]),
                                                        ("mark", 2)] + TAIL,
    }
    names = list(progs)
    cases, ans = run_many([progs[n] for n in names], block, tag="step3")
    assert cases is not None, ans
    by = dict(zip(names, cases))

    # S1
    it = by["S1_sync_static"]["items"]
    top = {x["id"]: x["d"] for x in it if x["k"] == "mark"}
    d12 = diff(top[1], top[2])
    cnt, bits = unpack(top[2][3])
    res["S1"] = {"syncReturned": [x for x in it if x["k"] == "act" and x["op"] == 1][0]["ok"],
                 "digestFieldsChangedBySync": {k: [hex(v[0]), hex(v[1])] for k, v in d12.items()},
                 "records": cnt, "bits": bin(bits), "expectedBits": bin(expect_bits(SP, True)),
                 # pm.sync(native) clears only the synced-currency slot (src/libraries/CurrencyReserves.sol:21-25), so
                 # the reserves slot keeps the value the static read returned; it is not read while the currency is 0
                 "afterResetDiffersFromBeforeOnlyIn": sorted(diff(top[1], top[3]))}
    if set(d12) != {"syncedCurrency", "reserves"} or bits != expect_bits(SP, True) or cnt != len(SP) or set(diff(top[1], top[3])) != {"reserves"}:
        res["viol"].append("S1")
    # S2
    it = by["S2_settle_static_unlocked"]["items"]
    un = [x for x in it if x["k"] == "act" and x["op"] == 0x0c][1]
    ch = un["child"]
    inner = {x["id"]: x["d"] for x in ch if x["k"] == "mark"}
    acts = [(x["op"], x["ok"], head_text(x["head"])) for x in ch if x["k"] == "act"]
    cnt2, bits2 = unpack(inner[10][3])
    top = {x["id"]: x["d"] for x in it if x["k"] == "mark"}
    res["S2"] = {"unlockOk": un["ok"], "callbackActs": acts, "records": cnt2, "bits": bin(bits2),
                 "expectedBits": bin(expect_bits(SP2, True)),
                 "changedBySettle": {k: [hex(v[0]), hex(v[1])] for k, v in diff(inner[10], inner[11]).items()},
                 "afterUnlockVsBefore": diff(top[1], top[2])}
    if bits2 != expect_bits(SP2, True) or set(diff(inner[10], inner[11])) - {"syncedCurrency"} or set(diff(top[1], top[2])) - {"reserves"} or un["ok"] != 1:
        res["viol"].append("S2")
    # S3
    it = by["S3_staticcall_self"]["items"]
    st = [x for x in it if x["k"] == "act" and x["op"] == 0x31][0]
    recs = [(x["k"], x.get("entry"), x["ok"], x.get("success"), head_text(x["head"])) for x in (st["child"] or [])]
    top = {x["id"]: x["d"] for x in it if x["k"] == "mark"}
    res["S3"] = {"staticcallOk": st["ok"], "records": recs, "digestUnchanged": top[1] == top[2]}
    if top[1] != top[2] or any(r[0] == "via" and r[3] == 1 for r in recs) or any(r[0] == "act" and r[2] == 1 for r in recs) or len(recs) != len(SP + SP2):
        res["viol"].append("S3")
    # controls: the same routes outside the static frame do change state
    it = by["CTL_same_routes_not_static"]["items"]
    chd = [x for x in it if x["k"] == "act" and x["op"] == 0x0f][0]
    recs = [(x["k"], x.get("entry"), x["ok"], x.get("success"), head_text(x["head"])) for x in (chd["child"] or [])]
    top = {x["id"]: x["d"] for x in it if x["k"] == "mark"}
    res["CTL_not_static"] = {"records": recs, "digestChanged": diff(top[1], top[2])}
    ctl_ok = all((r[0] == "via" and r[2] == 1 and r[3] == 1) or (r[0] == "act" and r[2] == 1) for r in recs) and len(recs) == len(SP) \
        and top[2][26] == top[1][26] + 5 and top[2][20] == top[1][20] - 7 * NAT and top[2][24] == 11 and top[2][25] == 1
    res["CTL_not_static"]["controlPassed"] = ctl_ok
    it = by["CTL_same_routes_not_static_unlocked"]["items"]
    un = [x for x in it if x["k"] == "act" and x["op"] == 0x0c][1]
    ch = un["child"] or []
    inner = {x["id"]: x["d"] for x in ch if x["k"] == "mark"}
    recs = [(x["k"], x.get("entry"), x["ok"], x.get("success"), head_text(x["head"])) for x in ch if x["k"] != "mark"]
    res["CTL_not_static_unlocked"] = {"unlockOk": un["ok"], "records": recs,
                                      "changedByRoutes": diff(inner[10], inner[11]) if 10 in inner and 11 in inner else None}
    ctl2 = un["ok"] == 1 and all(r[2] == 1 and r[3] == 1 for r in recs if r[0] == "via") and inner[11][7] != inner[10][7] or False
    res["CTL_not_static_unlocked"]["controlPassed"] = bool(un["ok"] == 1 and all(r[2] == 1 and r[3] == 1 for r in recs if r[0] == "via")
                                                           and inner[11][14] == inner[10][14] + 5 * NAT)
    json.dump(res, open(RES + "/step3.json", "w"), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


main()
