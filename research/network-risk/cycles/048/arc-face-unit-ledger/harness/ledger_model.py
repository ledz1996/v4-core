#!/usr/bin/env python3
"""Two currency ids over one balance: model of the PoolManager settle ledger (cycle 48, arc-face-unit-ledger).

One transition function `step` is used three ways, so that the solver model, the enumerated model and the
cases replayed against the compiled PoolManager cannot drift apart:
  * concrete (Python ints)  -> random / targeted op sequences with the expected state after every op
                               (gen_cases.py; replayed by tree/test/Ledger.t.sol against src/PoolManager.sol
                               and by live_ledger.py against Arc's real face inside one eth_call);
  * symbolic (z3 Ints)      -> bounded model checking of P, Q, R (bmc) and one-step inductive lemmas (induct).

State
  B      PoolManager native balance, wei
  A      attacker wallet (both attacker accounts together), wei, relative (may go negative = spent)
  sc     synced currency: 0 = native / none, 1 = the ERC-20 face of the native asset
  sr     synced reserves (face units)
  un     unlocked
  d[w][c]  transient delta of attacker account w in {0,1}, currency c in {0 native, 1 face}
  c[w][c]  ERC-6909 claims of attacker account w for id c
  Hn, Hf   honest entitlements (claims, liquidity, fees owed, protocol fees) in native wei / face units
  instrumentation: I (wei pushed since the last sync(face)), nsf (# sync(face)), nfeed (# sub-unit capable
  pushes, FEED with amount > 0), nfacein, nfs (# face settles), qviol (some face settle over-credited by
  >= u wei more than was pushed since its sync)

The face has unit u: balanceOf(a) = floor(native(a) / u), transfer(to, v) moves v*u wei.

Source lines modelled (src/, read in this cycle):
  PoolManager.sol:104-114 unlock, 279-288 sync, 291-297 take, 300-307 settle/settleFor, 310-319 clear,
  322-329 mint, 332-336 burn, 349-365 _settle, 368-378 _accountDelta; libraries/CurrencyReserves.sol;
  types/Currency.sol:40-96; libraries/SafeCast.sol:56-59 (uint256 -> int128, reverts at >= 2**127);
  ERC6909Claims.sol:208-217.
"""
import z3

INT128 = 1 << 127
OPEN, CLOSE, SYNC_N, SYNC_F, SETTLE, TAKE_N, TAKE_F, FACE_IN, FEED, MINT, BURN, CLEAR, NOP = range(13)
NAMES = ["OPEN", "CLOSE", "SYNC_N", "SYNC_F", "SETTLE", "TAKE_N", "TAKE_F", "FACE_IN", "FEED", "MINT", "BURN",
         "CLEAR", "NOP"]
FIELDS = ["B", "A", "sc", "sr", "un", "d00", "d01", "d10", "d11", "c00", "c01", "c10", "c11",
          "I", "nsf", "nfeed", "nfacein", "nfs", "qviol"]

# Faults that can be planted in the model (negative controls). None = faithful model.
FAULTS = ("ceil", "no_reset", "stale_reserves", "value_with_face", "double_id", "take_face_1wei")


def _sym(*xs):
    return any(isinstance(x, z3.ExprRef) for x in xs)


def ite(c, a, b):
    if isinstance(c, z3.ExprRef):
        return z3.If(c, a, b)
    return a if c else b


def and_(*xs):
    if _sym(*xs):
        return z3.And(*[x if isinstance(x, z3.ExprRef) else z3.BoolVal(bool(x)) for x in xs])
    return all(xs)


def or_(*xs):
    if _sym(*xs):
        return z3.Or(*[x if isinstance(x, z3.ExprRef) else z3.BoolVal(bool(x)) for x in xs])
    return any(xs)


def not_(x):
    return z3.Not(x) if isinstance(x, z3.ExprRef) else (not x)


def fdiv(a, b):
    # floor division for non-negative a and positive constant b (z3 Int `/` is integer division)
    return a / b if _sym(a, b) else a // b


def b2i(x):
    return ite(x, 1, 0)


def init_state(B=0, sr=0):
    s = {k: 0 for k in FIELDS}
    s["B"] = B
    s["sr"] = sr
    s["un"] = False
    s["qviol"] = False
    return s


def step(s, op, u, fault=None):
    """Returns (ok, s'). If ok is false the PoolManager call reverts and s' must not be used.
    op = (kind, who, rcp, cur, amt)."""
    kind, who, rcp, cur, amt = op
    B, A, sc, sr, un = s["B"], s["A"], s["sc"], s["sr"], s["un"]
    D = [[s["d00"], s["d01"]], [s["d10"], s["d11"]]]
    C = [[s["c00"], s["c01"]], [s["c10"], s["c11"]]]

    def sel2(tab, w, c):  # tab[w][c] with possibly symbolic w, c
        return ite(w == 0, ite(c == 0, tab[0][0], tab[0][1]), ite(c == 0, tab[1][0], tab[1][1]))

    small = amt < INT128
    face_now = fdiv(B, u)
    if fault == "ceil":
        face_now = fdiv(B + (u - 1), u)
    all_zero = and_(D[0][0] == 0, D[0][1] == 0, D[1][0] == 0, D[1][1] == 0)

    is_ = [kind == k for k in range(13)]
    native_settle = and_(is_[SETTLE], sc == 0)
    face_settle = and_(is_[SETTLE], sc == 1)
    if fault == "value_with_face":
        # planted: msg.value is accepted (and credited as native) while the face is synced
        native_settle = and_(is_[SETTLE], or_(sc == 0, amt > 0))
        face_settle = and_(is_[SETTLE], sc == 1, amt == 0)
    paid_face = face_now - sr
    d_cur = sel2(D, who, cur)
    c_cur = sel2(C, who, cur)

    ok = or_(
        and_(is_[OPEN], not_(un)),
        and_(is_[CLOSE], un, all_zero),
        is_[SYNC_N],
        is_[SYNC_F],
        and_(native_settle, un, small),
        and_(face_settle, un, amt == 0, paid_face >= 0, paid_face < INT128),
        and_(is_[TAKE_N], un, small, B >= amt),
        and_(is_[TAKE_F], un, small, B >= (amt if fault == "take_face_1wei" else amt * u)),
        is_[FACE_IN],
        is_[FEED],
        and_(is_[MINT], un, small),
        and_(is_[BURN], un, small, c_cur >= amt),
        and_(is_[CLEAR], un, small, amt == d_cur),
        is_[NOP],
    )

    face_out = amt if fault == "take_face_1wei" else amt * u
    # --- balances ---------------------------------------------------------------------------------
    dB = ite(native_settle, amt,
             ite(is_[TAKE_N], -amt,
                 ite(is_[TAKE_F], -face_out,
                     ite(is_[FACE_IN], amt * u,
                         ite(is_[FEED], amt, 0)))))
    dA = -dB  # wei only move between the manager and the attacker (honest accounts are passive)
    n = dict(s)
    n["B"] = B + dB
    n["A"] = A + dA

    # --- synced currency / reserves ---------------------------------------------------------------
    keep_sync = (fault == "no_reset")
    n["sc"] = ite(is_[SYNC_F], 1, ite(or_(is_[SYNC_N], (False if keep_sync else face_settle)), 0, sc))
    if fault == "stale_reserves":
        n["sr"] = ite(and_(is_[SYNC_F], sc == 0, sr == 0), face_now, sr)  # planted: reserves only written once
    else:
        n["sr"] = ite(is_[SYNC_F], face_now, sr)
    n["un"] = ite(is_[OPEN], True, ite(is_[CLOSE], False, un))

    # --- deltas -------------------------------------------------------------------------------------
    for w in (0, 1):
        for c in (0, 1):
            cur_d = D[w][c]
            add = 0
            # settle credits `rcp` in the synced currency
            credit_native = and_(native_settle, rcp == w, c == 0)
            credit_face = and_(face_settle, rcp == w, c == 1)
            if fault == "double_id":
                # planted: a face settle is also credited under the native id at wei size
                credit_native2 = and_(face_settle, rcp == w, c == 0)
                add = ite(credit_native2, paid_face * u, add)
            add = ite(credit_native, amt, add)
            add = ite(credit_face, paid_face, add)
            add = ite(and_(is_[TAKE_N], who == w, c == 0), -amt, add)
            add = ite(and_(is_[TAKE_F], who == w, c == 1), -amt, add)
            add = ite(and_(is_[MINT], who == w, cur == c), -amt, add)
            add = ite(and_(is_[BURN], who == w, cur == c), amt, add)
            add = ite(and_(is_[CLEAR], who == w, cur == c), -cur_d, add)
            n["d%d%d" % (w, c)] = cur_d + add
            cadd = ite(and_(is_[MINT], who == w, cur == c), amt, ite(and_(is_[BURN], who == w, cur == c), -amt, 0))
            n["c%d%d" % (w, c)] = C[w][c] + cadd

    # --- instrumentation ----------------------------------------------------------------------------
    pushed = ite(is_[FACE_IN], amt * u, ite(is_[FEED], amt, 0))
    n["I"] = ite(is_[SYNC_F], 0, s["I"] + pushed)
    n["nsf"] = s["nsf"] + b2i(is_[SYNC_F])
    n["nfeed"] = s["nfeed"] + b2i(and_(is_[FEED], amt > 0))
    n["nfacein"] = s["nfacein"] + b2i(and_(is_[FACE_IN], amt > 0))
    n["nfs"] = s["nfs"] + b2i(face_settle)
    # Q: a face settle credits paid_face units = paid_face*u wei; what was really pushed since its sync is I.
    n["qviol"] = or_(s["qviol"], and_(face_settle, paid_face * u - s["I"] >= u))
    return ok, n


def nonzero_count(s):
    return sum(1 for k in ("d00", "d01", "d10", "d11") if s[k] != 0)


def run_concrete(B0, u, ops, fault=None, sr0=0):
    """Concrete run with PoolManager revert semantics: a failing op is a no-op; a CLOSE reached with open
    deltas reverts the whole unlock (state goes back to just before its OPEN); a trailing open unlock is
    closed implicitly. Returns the list of (ok, state-after) per op and the final state."""
    s = init_state(B0, sr0)
    snap = None
    out = []
    for op in ops:
        kind = op[0]
        if kind == CLOSE and s["un"]:
            ok, n = step(s, op, u, fault)
            if ok:
                s, snap = n, None
            else:
                s, snap = snap, None  # unlock reverted
            out.append((bool(ok), dict(s)))
            continue
        ok, n = step(s, op, u, fault)
        if ok:
            if kind == OPEN:
                snap = dict(s)
            s = n
        out.append((bool(ok), dict(s)))
    if s["un"]:
        ok, n = step(s, (CLOSE, 0, 0, 0, 0), u, fault)
        s = n if ok else snap
    return out, s


# ---- symbolic --------------------------------------------------------------------------------------

def sym_state(tag):
    s = {}
    for k in FIELDS:
        s[k] = z3.Bool("%s_%s" % (k, tag)) if k in ("un", "qviol") else z3.Int("%s_%s" % (k, tag))
    return s


def sym_op(t):
    return (z3.Int("kind_%d" % t), z3.Int("who_%d" % t), z3.Int("rcp_%d" % t), z3.Int("cur_%d" % t),
            z3.Int("amt_%d" % t))


def op_domain(op):
    kind, who, rcp, cur, amt = op
    return z3.And(kind >= 0, kind <= 12, who >= 0, who <= 1, rcp >= 0, rcp <= 1, cur >= 0, cur <= 1, amt >= 0)


def attacker_value(s, u):
    """Wallet plus claims, in wei (a face claim is redeemable for u wei)."""
    return s["A"] + s["c00"] + s["c10"] + u * (s["c01"] + s["c11"])


def bmc(K, u, prop, fault=None, timeout_ms=900000, single=False):
    """Bounded check to depth K. Returns (result, model-trace or None).
    prop in: P (attacker net > 0), Pbound (net > (u-1)*#sync(face)), Ppush (net > (u-1)*#feeds),
             Q (some face settle over-credits by >= u wei), R (honest entitlement uncovered by more than
             (u-1)*#face-settles at a locked state)."""
    sol = z3.Solver()
    sol.set("timeout", timeout_ms)
    Hn, Hf, B0, sr0 = z3.Ints("Hn Hf B0 sr0")
    s = init_state(B0, sr0)
    sol.add(B0 >= 0, sr0 >= 0, Hn >= 0, Hf >= 0, B0 >= Hn + u * Hf)
    ops, states = [], [s]
    r_viol = []
    for t in range(K):
        op = sym_op(t)
        sol.add(op_domain(op))
        if single:  # one attacker account only (who = recipient = account 0)
            sol.add(op[1] == 0, op[2] == 0)
        ok, n = step(s, op, u, fault)
        sol.add(ok)
        # name the next state so the trace can be read back
        ns = sym_state(t + 1)
        for k in FIELDS:
            sol.add(ns[k] == n[k])
        s = ns
        ops.append(op)
        states.append(s)
        # R at every locked state: all claims (honest + attacker) vs balance
        liab = Hn + u * Hf + s["c00"] + s["c10"] + u * (s["c01"] + s["c11"])
        r_viol.append(z3.And(z3.Not(s["un"]), liab - s["B"] > (u - 1) * s["nfs"]))
    end = states[-1]
    sol.add(z3.Not(end["un"]))
    net = attacker_value(end, u) - 0
    if prop == "P":
        sol.add(net > 0)
    elif prop == "Pbound":
        sol.add(net > (u - 1) * end["nsf"])
    elif prop == "Ppush":
        sol.add(net > (u - 1) * end["nfeed"])
    elif prop == "Q":
        sol.add(end["qviol"])
    elif prop == "R":
        sol.add(z3.Or(*r_viol))
    else:
        raise ValueError(prop)
    res = sol.check()
    trace = None
    if res == z3.sat:
        m = sol.model()
        ev = lambda x: m.eval(x, model_completion=True)
        trace = {"B0": ev(B0).as_long(), "sr0": ev(sr0).as_long(), "Hn": ev(Hn).as_long(), "Hf": ev(Hf).as_long(),
                 "u": u, "ops": [], "net": ev(net).as_long()}
        for t, op in enumerate(ops):
            trace["ops"].append([ev(x).as_long() for x in op])
    return str(res), trace


def phi(s, u):
    """Potential 1: value of the attacker's wallet, claims and open deltas plus the credit a pending face
    sync could still pay, bounded by what entered the balance above the synced reserves."""
    v = attacker_value(s, u) + s["d00"] + s["d10"] + u * (s["d01"] + s["d11"])
    pend = s["B"] - u * s["sr"]
    return v + ite(s["sc"] == 1, ite(pend > 0, pend, 0), 0)


def psi(s, u):
    """Potential 2: same, but the pending term is the exact credit a face settle would give now."""
    v = attacker_value(s, u) + s["d00"] + s["d10"] + u * (s["d01"] + s["d11"])
    pend = u * (fdiv(s["B"], u) - s["sr"])
    return v + ite(s["sc"] == 1, ite(pend > 0, pend, 0), 0)


def induct(u, which, fault=None, timeout_ms=600000):
    """One-step lemmas over an arbitrary state (unbounded depth):
      phi:  every successful op changes phi by <= (u-1) * [op is sync(face)]
      psi:  every successful op changes psi by <= (u-1) * [op is FEED with amount > 0]
      cons: every successful op keeps B + A constant (wei are conserved between manager and attacker)
    With phi(start of transaction) = psi(start) = A0 (nothing synced, no deltas, claims counted as 0) and
    phi, psi >= attacker value at any locked state, the attacker's net over any number of ops is
    <= (u-1) * min(#sync(face), #feeds)."""
    sol = z3.Solver()
    sol.set("timeout", timeout_ms)
    s = sym_state("s")
    op = sym_op(0)
    sol.add(op_domain(op))
    sol.add(s["B"] >= 0, s["sr"] >= 0, z3.Or(s["sc"] == 0, s["sc"] == 1))
    for k in ("c00", "c01", "c10", "c11", "I", "nsf", "nfeed", "nfacein", "nfs"):
        sol.add(s[k] >= 0)
    ok, n = step(s, op, u, fault)
    sol.add(ok)
    kind, amt = op[0], op[4]
    if which == "phi":
        sol.add(phi(n, u) - phi(s, u) > (u - 1) * z3.If(kind == SYNC_F, 1, 0))
    elif which == "psi":
        sol.add(psi(n, u) - psi(s, u) > (u - 1) * z3.If(z3.And(kind == FEED, amt > 0), 1, 0))
    elif which == "cons":
        sol.add(n["B"] + n["A"] != s["B"] + s["A"])
    else:
        raise ValueError(which)
    res = sol.check()
    wit = None
    if res == z3.sat:
        m = sol.model()
        wit = {k: str(m.eval(s[k], model_completion=True)) for k in FIELDS}
        wit["op"] = [m.eval(x, model_completion=True).as_long() for x in op]
    return str(res), wit


def fmt_ops(ops):
    out = []
    for kind, who, rcp, cur, amt in ops:
        if kind == NOP:
            continue
        nm = NAMES[kind]
        if kind in (OPEN, CLOSE, SYNC_N, SYNC_F):
            out.append(nm)
        elif kind == SETTLE:
            out.append("SETTLE(by=%d,for=%d,value=%d)" % (who, rcp, amt))
        elif kind in (MINT, BURN, CLEAR):
            out.append("%s(by=%d,id=%s,%d)" % (nm, who, "face" if cur else "native", amt))
        else:
            out.append("%s(by=%d,%d)" % (nm, who, amt))
    return " ; ".join(out)
