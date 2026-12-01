#!/usr/bin/env python3
"""Generates op sequences with the expected ledger state after every op (from ledger_model.step) for
tree/test/Ledger.t.sol and live_ledger.py.

  python3 -I gen_cases.py <outdir> [--fault NAME] [--seed N] [--ops N] [--nseq N] [--live [--unit U]]

File format (32-byte big-endian words): unit, honest deposit, nops, honest-can-withdraw-everything (0/1),
then per op 20 words: kind who rcp cur amt | ok B sc sr un d00 d01 d10 d11 c00 c01 c10 c11 nonzeroCount wallet.
"""
import json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger_model as M
from ledger_model import (OPEN, CLOSE, SYNC_N, SYNC_F, SETTLE, TAKE_N, TAKE_F, FACE_IN, FEED, MINT, BURN, CLEAR,
                          NOP, INT128)

MASK = (1 << 256) - 1
VALUE_CAP = 10**22


class Runner:
    """Incremental version of ledger_model.run_concrete (same revert semantics)."""

    def __init__(self, B0, u, fault=None):
        self.u, self.fault = u, fault
        self.s = M.init_state(B0, 0)
        self.snap = None
        self.ops, self.recs = [], []

    def apply(self, op):
        s, u = self.s, self.u
        kind = op[0]
        ok, n = M.step(s, op, u, self.fault)
        if kind == CLOSE and s["un"]:
            if ok:
                self.s, self.snap = n, None
            else:
                self.s, self.snap = self.snap, None
        elif ok:
            if kind == OPEN:
                self.snap = dict(s)
            self.s = n
        self.ops.append(op)
        self.recs.append((bool(ok), dict(self.s)))
        return bool(ok)


def amounts(rng, s, u, value_op):
    B = s["B"]
    c = [0, 1, 2, u - 1, u, u + 1, B % u, u - (B % u), rng.randrange(0, 50), rng.randrange(0, 3 * u + 1),
         rng.randrange(0, 10**18), B // u, B // u + 1, B, B + 1, 2 * u - 1, 2 * u, rng.randrange(0, 5)]
    for k in ("d00", "d01", "d10", "d11", "c00", "c01", "c10", "c11"):
        c.append(abs(s[k]))
        c.append(abs(s[k]) + rng.choice((-1, 0, 0, 1)))
    if not value_op:
        c += [INT128, INT128 - 1]
    v = max(0, rng.choice(c))
    if value_op:
        v = min(v, VALUE_CAP)
    return v


def resolve(rng, r, clear=True):
    """Emit ops that try to bring every delta to zero (not always successfully, on purpose)."""
    u = r.u
    for w in (0, 1):
        for c in (0, 1):
            d = r.s["d%d%d" % (w, c)]
            if d == 0:
                continue
            by = rng.randrange(2)
            if d > 0:
                pick = rng.random()
                need = d if c == 0 else d * u
                if pick < 0.5 and r.s["B"] >= need:
                    r.apply((TAKE_N if c == 0 else TAKE_F, w, 0, c, d))
                elif pick < 0.85 or not clear:
                    r.apply((MINT, w, 0, c, d))
                else:
                    r.apply((CLEAR, w, 0, c, d))
            else:
                owe = -d
                if r.s["c%d%d" % (w, c)] >= owe and rng.random() < 0.4:
                    r.apply((BURN, w, 0, c, owe))
                elif c == 0:
                    if owe > VALUE_CAP:
                        continue
                    r.apply((SYNC_N, by, 0, 0, 0))
                    r.apply((SETTLE, by, w, 0, owe))
                else:
                    if owe * u > VALUE_CAP:
                        continue
                    r.apply((SYNC_F, by, 0, 0, 0))
                    rem = r.s["B"] % u
                    if u > 1 and rem and rng.random() < 0.5:
                        r.apply((FEED, by, 0, 0, owe * u - rem))  # the skim: pay less than owe*u wei
                    elif rng.random() < 0.5:
                        r.apply((FACE_IN, by, 0, 0, owe))
                    else:
                        r.apply((FEED, by, 0, 0, owe * u))
                    r.apply((SETTLE, by, w, 0, 0))


def random_seq(rng, B0, u, nops, fault=None):
    r = Runner(B0, u, fault)
    while len(r.ops) < nops:
        s = r.s
        w, rcp, cur = rng.randrange(2), rng.randrange(2), rng.randrange(2)
        if not s["un"]:
            x = rng.random()
            if x < 0.42:
                r.apply((OPEN, w, 0, 0, 0))
            elif x < 0.57:
                r.apply((SYNC_F, w, 0, 0, 0))
            elif x < 0.64:
                r.apply((SYNC_N, w, 0, 0, 0))
            elif x < 0.76:
                r.apply((FEED, w, 0, 0, amounts(rng, s, u, True)))
            elif x < 0.84:
                r.apply((FACE_IN, w, 0, 0, min(amounts(rng, s, u, True), VALUE_CAP // u)))
            elif x < 0.97:  # must be refused while locked
                k = rng.choice((SETTLE, TAKE_N, TAKE_F, MINT, BURN, CLEAR))
                r.apply((k, w, rcp, cur, rng.choice((0, 1, amounts(rng, s, u, k == SETTLE)))))
            elif x < 0.99:
                r.apply((CLOSE, 0, 0, 0, 0))
            else:
                r.apply((NOP, 0, 0, 0, 0))
            continue
        x = rng.random()
        if x < 0.10:
            resolve(rng, r)
            r.apply((CLOSE, 0, 0, 0, 0))
        elif x < 0.115:
            r.apply((CLOSE, 0, 0, 0, 0))  # possibly with open deltas: the unlock reverts
        elif x < 0.20:
            r.apply((SYNC_F, w, 0, 0, 0))
        elif x < 0.24:
            r.apply((SYNC_N, w, 0, 0, 0))
        elif x < 0.38:
            if s["sc"] == 1 and rng.random() < 0.85:
                r.apply((SETTLE, w, rcp, 0, 0))
            else:
                r.apply((SETTLE, w, rcp, 0, amounts(rng, s, u, True)))
        elif x < 0.48:
            r.apply((TAKE_N, w, 0, 0, amounts(rng, s, u, False)))
        elif x < 0.58:
            r.apply((TAKE_F, w, 0, 1, amounts(rng, s, u, False)))
        elif x < 0.66:
            r.apply((FACE_IN, w, 0, 0, min(amounts(rng, s, u, True), VALUE_CAP // u)))
        elif x < 0.78:
            r.apply((FEED, w, 0, 0, amounts(rng, s, u, True)))
        elif x < 0.85:
            r.apply((MINT, w, 0, cur, amounts(rng, s, u, False)))
        elif x < 0.92:
            r.apply((BURN, w, 0, cur, amounts(rng, s, u, False)))
        elif x < 0.97:
            r.apply((CLEAR, w, 0, cur, amounts(rng, s, u, False)))
        elif x < 0.985:
            r.apply((OPEN, w, 0, 0, 0))  # nested unlock, must be refused
        else:
            r.apply((NOP, 0, 0, 0, 0))
    if r.s["un"]:
        resolve(rng, r)
        r.apply((CLOSE, 0, 0, 0, 0))
    return r


def tight_seq(rng, B0, u, nops, fault=None):
    """Gain-oriented random sequences: the attacker never pays more than the completing feed."""
    r = Runner(B0, u, fault)
    while len(r.ops) < nops:
        w = rng.randrange(2)
        r.apply((OPEN, w, 0, 0, 0))
        for _ in range(rng.randrange(1, 7)):
            by, to = rng.randrange(2), rng.randrange(2)
            if rng.random() < 0.7:
                a = rng.choice((1, 1, 2, u - 1, u + 1, rng.randrange(0, 3 * u + 1)))
                if r.s["B"] >= a:
                    r.apply((TAKE_N, by, 0, 0, a))
            r.apply((SYNC_F, by, 0, 0, 0))
            j = rng.randrange(1, 4)
            rem = r.s["B"] % u
            if rem:
                r.apply((FEED, by, 0, 0, j * u - rem))
            elif rng.random() < 0.5:
                r.apply((FACE_IN, by, 0, 0, j))
            else:
                r.apply((FEED, by, 0, 0, j * u))
            if rng.random() < 0.2:
                r.apply((TAKE_N, by, 0, 0, rng.choice((1, rem + 1))) if r.s["B"] > rem else (NOP, 0, 0, 0, 0))
            r.apply((SETTLE, by, to, 0, 0))
        resolve(rng, r, clear=False)
        r.apply((CLOSE, 0, 0, 0, 0))
    return r


def known_seq(B0, u, rounds, fault=None):
    """The known sequence (single round on the existing remainder, then self-generated rounds) and the
    solver's shape (mint instead of take). With u = 1 the same ops are the control."""
    r = Runner(B0, u, fault)
    a = r.apply
    a((OPEN, 0, 0, 0, 0)); a((SYNC_F, 0, 0, 0, 0)); a((FEED, 0, 0, 0, u - (B0 % u))); a((SETTLE, 0, 0, 0, 0))
    a((TAKE_F, 0, 0, 1, 1)); a((CLOSE, 0, 0, 0, 0))
    a((OPEN, 1, 0, 0, 0))
    for _ in range(rounds):
        a((TAKE_N, 1, 0, 0, 1)); a((SYNC_F, 0, 0, 0, 0)); a((FEED, 0, 0, 0, 1)); a((SETTLE, 0, 1, 0, 0))
        a((TAKE_F, 1, 0, 1, 1))
    a((SYNC_N, 1, 0, 0, 0)); a((SETTLE, 1, 1, 0, rounds)); a((CLOSE, 0, 0, 0, 0))
    # solver shape: sync before the unlock, mint the credit as a claim
    a((TAKE_N, 0, 0, 0, 1))  # refused while locked
    a((SYNC_F, 1, 0, 0, 0)); a((FEED, 1, 0, 0, 2 * u - 1 if u > 1 else 1)); a((OPEN, 0, 0, 0, 0))
    a((SETTLE, 0, 0, 0, 0)); a((MINT, 0, 0, 1, r.s["d01"])); a((CLOSE, 0, 0, 0, 0))
    return r


def encode(r, B0):
    u = r.u
    full = 1 if r.s["B"] >= B0 else 0
    words = [u, B0, len(r.ops), full]
    for op, (ok, s) in zip(r.ops, r.recs):
        words += list(op)
        words += [int(ok), s["B"], s["sc"], s["sr"], int(bool(s["un"])), s["d00"], s["d01"], s["d10"], s["d11"],
                  s["c00"], s["c01"], s["c10"], s["c11"], M.nonzero_count(s), s["A"]]
    return b"".join((w & MASK).to_bytes(32, "big") for w in words)


def props(r, B0):
    """Model-level properties of the finished sequence (faithful model only)."""
    s, u = r.s, r.u
    net = M.attacker_value(s, u)
    claims = s["c00"] + s["c10"] + u * (s["c01"] + s["c11"])
    return {"net": net, "bound_sync": (u - 1) * s["nsf"], "bound_feed": (u - 1) * s["nfeed"],
            "P_holds": net <= 0, "Pbound_holds": net <= (u - 1) * min(s["nsf"], s["nfeed"]),
            "Q_holds": not s["qviol"], "R_holds": B0 + claims - s["B"] <= (u - 1) * s["nfs"],
            "shortfall": max(0, B0 + claims - s["B"]), "nfs": s["nfs"], "B_end": s["B"]}


def main():
    out = sys.argv[1]
    arg = lambda k, d: (sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d)
    fault = arg("--fault", None)
    seed = int(arg("--seed", "48"))
    nops = int(arg("--ops", "700"))
    nseq = int(arg("--nseq", "16"))
    live = "--live" in sys.argv
    live_unit = int(arg("--unit", str(10**12)))
    os.makedirs(out, exist_ok=True)
    U = 10**12
    units = [U, 1, U, 1, U, 1, 1000, 7, U, 1, U, 2, U, 1, U, 10**6]
    deposits = [15 * 10**17 + 777000000001, 15 * 10**17 + 777000000001, 5 * 10**11, 5 * 10**11, 10**18, 10**18,
                123456789, 0, 3 * U + 1, 1, 7 * 10**20 + 999999999999, 10**9 + 1, 0, 10**15, U - 1, 10**13 + 5]
    summary = []
    for i in range(nseq):
        u = live_unit if live else units[i % 16]
        B0 = deposits[i % 16]
        rng = random.Random(seed * 1000 + i)
        if i < 2:
            r = known_seq(B0, u, 25 if not live else 6, fault)
        elif i >= 12 and not live:
            r = tight_seq(rng, B0, u, nops, fault)
        else:
            r = random_seq(rng, B0, u, nops, fault)
        data = encode(r, B0)
        open(os.path.join(out, "seq_%d.bin" % i), "wb").write(data)
        row = {"seq": i, "u": u, "B0": B0, "ops": len(r.ops), "ok_ops": sum(1 for ok, _ in r.recs if ok),
               "closed_unlocks": sum(1 for op, (ok, _) in zip(r.ops, r.recs) if op[0] == CLOSE and ok),
               "reverted_unlocks": sum(1 for j, (op, (ok, _)) in enumerate(zip(r.ops, r.recs))
                                       if op[0] == CLOSE and not ok and j and r.recs[j - 1][1]["un"]),
               "face_settles": r.s["nfs"], "honest_full": int(r.s["B"] >= B0)}
        row.update(props(r, B0))
        if fault is None:
            assert row["Pbound_holds"] and row["Q_holds"] and row["R_holds"], row
            if u == 1:
                assert row["P_holds"] and row["honest_full"] == 1, row
        summary.append(row)
    json.dump({"fault": fault, "seed": seed, "sequences": summary}, open(os.path.join(out, "summary.json"), "w"), indent=1)
    for row in summary:
        print(json.dumps(row))


if __name__ == "__main__":
    main()
