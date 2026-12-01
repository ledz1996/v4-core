#!/usr/bin/env python3
"""Part 4: PoolManager flash-accounting bookkeeping as theorems on bit-vector models written from the source
text of src/PoolManager.sol (lines cited per model). Each theorem has a planted-fault negative control.
The model is checked against the compiled PoolManager by harness/AcctModel.t.sol (forge)."""
import sys, time, json
from z3 import *
RES = []
def run(name, cons, expect, timeout=600000):
    s = SolverFor("QF_BV"); s.set("timeout", timeout); s.add(*cons)
    t = time.time(); r = s.check(); dt = time.time() - t
    e = dict(query=name, result=str(r), expected=expect, ok=str(r) == expect, seconds=round(dt, 2))
    if r == sat:
        m = s.model(); e["cex"] = {str(d): str(m[d]) for d in m.decls()}
    RES.append(e)
    print(f"{name:80s} {str(r):8s} expect {expect:6s} {'OK' if e['ok'] else '<<< MISMATCH'} {dt:.1f}s", flush=True)
W = 256
Z = BitVecVal(0, W); ONE = BitVecVal(1, W)

def account_delta(prev, cnt, d128, fault=None):
    """PoolManager._accountDelta (368-378) + CurrencyDelta.applyDelta (checked int256 add) + NonzeroDeltaCount
    (wrapping add/sub). Returns (reverts, newDelta, newCount)."""
    d = SignExt(W - 128, d128)
    nxt = prev + d
    ovf = Or(And(prev > 0, d > 0, nxt < 0), And(prev < 0, d < 0, nxt >= 0))   # 0.8 checked int256 add
    if fault == "no_zero_return":
        early = BoolVal(False)
    else:
        early = (d128 == 0)
    dec = cnt - ONE if fault != "missing_decrement" else cnt
    newc = If(nxt == 0, dec, If(prev == 0, cnt + ONE, cnt))
    return (And(Not(early), ovf), If(early, prev, nxt), If(early, cnt, newc))

def nz(x): return If(x != 0, ONE, Z)

def count_step():
    prev = BitVec("prev", W); cnt = BitVec("cnt", W); d = BitVec("d", 128)
    for f in (None, "no_zero_return", "missing_decrement"):
        rv, nd, nc = account_delta(prev, cnt, d, f)
        # local lemma: count changes by exactly [next!=0] - [prev!=0]  => with induction over any call sequence
        # (only _accountDelta writes the delta slots and the count), count == #nonzero deltas always.
        run(f"accountDelta: dCount == [next!=0]-[prev!=0] {f or ''}", [Not(rv), nc - cnt != nz(nd) - nz(prev)],
            "sat" if f else "unsat")

def count_bmc(steps=6, fault=None):
    # 2 accounts x 2 currencies = 4 slots, any sequence of `steps` calls, count starts 0 with all deltas 0
    slots = [BitVecVal(0, W) for _ in range(4)]
    cnt = BitVecVal(0, W); cons = []
    for k in range(steps):
        idx = BitVec(f"i{k}", 2); d = BitVec(f"d{k}", 128)
        cur = If(idx == 0, slots[0], If(idx == 1, slots[1], If(idx == 2, slots[2], slots[3])))
        rv, nd, nc = account_delta(cur, cnt, d, fault)
        cons.append(Not(rv))  # reverted calls leave state unchanged (whole call frame reverts); consider successful ones
        slots = [If(idx == j, nd, slots[j]) for j in range(4)]
        cnt = nc
    total = nz(slots[0]) + nz(slots[1]) + nz(slots[2]) + nz(slots[3])
    run(f"BMC {steps} calls, 4 slots: count == #nonzero {fault or ''}", cons + [cnt != total], "sat" if fault else "unsat")

def settle():
    # _settle (349-365); sync (279-288): native sync resets the synced currency
    synced = BitVec("synced", 160); R = BitVec("R", W); B = BitVec("B", W); v = BitVec("v", W)
    for f in (None, "no_value_check", "credit_both"):
        nativeBranch = synced == 0
        revert = Or(And(Not(nativeBranch), v != 0) if f not in ("no_value_check", "credit_both") else BoolVal(False),
                    And(Not(nativeBranch), ULT(B, R)),                              # checked sub
                    UGT(If(nativeBranch, v, B - R), BitVecVal(2**127 - 1, W)))      # toInt128
        paid = If(nativeBranch, v, B - R)
        if f == "credit_both": paid = If(nativeBranch, v, B - R + v)   # also drops the msg.value check (else equivalent)
        credit_native = If(nativeBranch, paid, Z)
        credit_token = If(nativeBranch, Z, paid)
        # spec: what the PoolManager received in this call, in the currency credited
        good = Or(And(nativeBranch, credit_native == v, credit_token == 0),
                  And(Not(nativeBranch), v == 0, credit_native == 0, credit_token == B - R))
        run(f"settle credits exactly msg.value (native) or exactly balance-rise (token), never both {f or ''}",
            [Not(revert), Not(good)], "sat" if f else "unsat")

def mint_burn():
    idv = BitVec("id", W); amt = BitVec("amt", W); prev = BitVec("prev", W); cnt = BitVec("cnt", W)
    claim = BitVec("claim", W)
    for f in (None, "claim_untruncated"):
        cur = Extract(159, 0, idv)                       # CurrencyLibrary.fromId
        claim_id = ZeroExt(96, cur) if f is None else idv  # currency.toId() at PoolManager.sol:327/335
        tooBig = UGT(amt, BitVecVal(2**127 - 1, W))      # toInt128
        a128 = Extract(127, 0, amt)
        # mint: delta(currency) -= amt ; claims[to][claim_id] += amt (checked)
        rv, nd, nc = account_delta(prev, cnt, -a128)
        cl_ovf = ULT(claim + amt, claim)
        ok = And(Not(tooBig), Not(rv), Not(cl_ovf))
        # the claim token id must be exactly the currency whose delta moved, and the amounts equal and opposite
        run(f"mint: claim[id(currency)] += a and delta[currency] -= a {f or ''}",
            [ok, Or(claim_id != ZeroExt(96, cur), (nd - prev) + amt != 0)], "sat" if f else "unsat")
        rv, nd, nc = account_delta(prev, cnt, a128)
        ok = And(Not(tooBig), Not(rv), UGE(claim, amt))
        run(f"burn: claim[id(currency)] -= a and delta[currency] += a {f or ''}",
            [ok, Or(claim_id != ZeroExt(96, cur), (nd - prev) - amt != 0)], "sat" if f else "unsat")

def clear():
    amt = BitVec("amt", W); cur = BitVec("cur", W); cnt = BitVec("cnt", W)
    for f in (None, "wrapping_cast"):
        if f is None:
            castRev = UGT(amt, BitVecVal(2**127 - 1, W)); a128 = Extract(127, 0, amt)
        else:
            castRev = BoolVal(False); a128 = Extract(127, 0, amt)   # int128(amount) without the check
        mismatch = SignExt(128, a128) != cur                         # 314: amountDelta != current
        rv, nd, nc = account_delta(cur, cnt, -a128)
        ok = And(Not(castRev), Not(mismatch), Not(rv))
        run(f"clear: only a delta >= 0 can be cleared and it ends at 0 {f or ''}", [ok, Or(cur < 0, nd != 0)], "sat" if f else "unsat")

if __name__ == "__main__":
    count_step(); count_bmc(6); count_bmc(6, "missing_decrement"); count_bmc(6, "no_zero_return")
    settle(); mint_burn(); clear()
    json.dump(RES, open(sys.argv[1] if len(sys.argv) > 1 else "accounting_z3.json", "w"), indent=1)
    print("ALL OK" if all(r["ok"] for r in RES) else "SOME MISMATCH")
