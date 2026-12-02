"""Differential: Monad versioned-state port vs EIP-1153 journal reference over nested frame programs.

usage: python3 -I enumerate_frames.py <mode> [--fault F[,F]] [--seed N] [--n N] [--out FILE]
modes:
  exhaustive  all ordered trees of 1..3 frames (depth <= 4), per frame: address in {PM, X},
              status in {S,R,E,O} (top-level frame also RBV), call value 0, and in every gap
              between child calls one of {nothing, tstore k0, increment k0, tstore k1}
  exhaustive4 all ordered trees of exactly 4 frames (depth <= 4), same choices but gaps
              {nothing, increment k0}
  pmflow      PoolManager-shaped chains: EOA -> C(top) -> PM.unlock -> C.unlockCallback ->
              PM.op [-> T or H] with 1 or 2 PM.op siblings, writes at the Lock, NonzeroDeltaCount,
              CurrencyDelta and CurrencyReserves points before and after the late-TSTORE point,
              every status combination
  random      seeded random trees, up to 8 frames, depth <= 5, addresses {C, PM, T, H},
              keys {k0, k1}, tstore/increment/sstore ops, call values 0/1 (insufficient-balance
              path reachable)
faults (negative controls): error_accept, transient_outside, vs_nomerge, dirty_noprop, accept_norelabel,
  vs_reject_always (port side),
  ref_keep_oog (reference side)
"""
import itertools
import json
import random
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from monad_state_port import (MonadHost, RefHost, MonadAssert, SUCCESS, REVERT, ERROR, OOG, RBV,
                              INSUFFICIENT)

STATUSES = [SUCCESS, REVERT, ERROR, OOG]


class Node:
    __slots__ = ("addr", "value", "status", "ops", "late")

    def __init__(self, addr, status, ops, value=0):
        self.addr, self.status, self.ops, self.value = addr, status, ops, value


def run(host, root, addrs, keys, block_state, sender="EOA"):
    """Execute program; return list of observations (full visible view after every event)."""
    obs = []
    ctr = [0]

    def view(tag):
        v = [tag]
        for a in addrs:
            for k in keys:
                v.append(host.tload(a, k))
                v.append(host.sload(a, k))
            v.append(host.balance(a))
        obs.append(tuple(v))

    def frame(node, sender, depth):
        msg = {"sender": sender, "recipient": node.addr, "value": node.value, "depth": depth}
        r = host.begin_frame(msg)
        view(("enter", depth))
        if r == INSUFFICIENT:
            return INSUFFICIENT
        for op in node.ops:
            kind = op[0]
            if kind == "t":
                ctr[0] += 1
                host.tstore(node.addr, op[1], ctr[0])
            elif kind == "i":
                host.tstore(node.addr, op[1], host.tload(node.addr, op[1]) + 1)
            elif kind == "s":
                ctr[0] += 1
                host.sstore(node.addr, op[1], ctr[0])
            elif kind == "c":
                st = frame(op[1], node.addr, depth + 1)
                view(("ret", depth, st))
            view(("op", depth, kind))
        st = host.end_frame(msg, node.status)
        return st

    view(("start",))
    try:
        frame(root, sender, 0)
    except MonadAssert as e:
        e.partial = obs
        raise
    view(("popped",))
    try:
        final = host.end_tx()
    except MonadAssert as e:
        e.partial = obs
        raise
    # accounts never loaded into State keep their block-state value (BS:194-250 merges only current_)
    norm = []
    for a in sorted(set(addrs) | set(block_state) | set(final)):
        b, s = final.get(a, block_state.get(a, (0, {})))
        norm.append((a, b, tuple(sorted(s.items()))))
    obs.append(("final", tuple(norm)))
    return obs


def differential(root, addrs, keys, block_state, faults):
    pf = {f for f in faults if f != "ref_keep_oog"}
    rf = {f for f in faults if f == "ref_keep_oog"}
    try:
        a = run(MonadHost(block_state, frozenset(pf)), root, addrs, keys, block_state)
    except MonadAssert as e:
        b = run(RefHost(block_state, frozenset(rf)), root, addrs, keys, block_state)
        for i, (x, y) in enumerate(zip(e.partial, b)):
            if x != y:
                return ("diff_then_assert", str(e), i, x, y)
        return ("assert", str(e))
    b = run(RefHost(block_state, frozenset(rf)), root, addrs, keys, block_state)
    if a != b:
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return ("diff", i, x, y)
        return ("difflen", len(a), len(b))
    # after the transaction a fresh State must see empty transient storage (ET:458, ST:51-60)
    nxt = MonadHost(block_state, frozenset(pf))
    nxt.begin_frame({"sender": "EOA", "recipient": "PM", "value": 0, "depth": 0})
    for ad in addrs:
        for k in keys:
            if nxt.tload(ad, k) != 0:
                return ("next_tx_transient", ad, k)
    return None


# ------------------------------------------------------------------ program classification
def classify(root):
    """Counts the features the brief asks to cover."""
    f = set()

    def walk(n, depth, parent_failed):
        f.add(("depth", depth))
        failed = n.status != SUCCESS
        idx_last_call = max([i for i, op in enumerate(n.ops) if op[0] == "c"], default=-1)
        writes = [i for i, op in enumerate(n.ops) if op[0] in "tis"]
        if any(i > idx_last_call for i in writes) and n.status in (ERROR, OOG):
            f.add("late_write_then_fail")
            if depth == 0:
                f.add("late_write_then_fail_top")
        if any(i < idx_last_call for i in writes):
            f.add("write_before_call")
        if n.status in (ERROR, OOG) and depth == 0:
            f.add("top_level_fail")
        kids = [op[1] for op in n.ops if op[0] == "c"]
        for i in range(len(kids)):
            for j in range(len(kids)):
                if i < j and kids[i].status == SUCCESS and kids[j].status != SUCCESS:
                    f.add("accepted_then_rejected_sibling")
                if i < j and kids[i].status != SUCCESS and kids[j].status == SUCCESS:
                    f.add("rejected_then_accepted_sibling")
        for k in kids:
            walk(k, depth + 1, failed or parent_failed)
    walk(root, 0, False)
    return f


# ------------------------------------------------------------------ exhaustive trees
def shapes(n, maxdepth):
    """Ordered trees with exactly n nodes as nested tuples of children."""
    if n == 1:
        return [()]
    if maxdepth == 1:
        return []
    out = []
    # children forest with n-1 nodes
    for forest in forests(n - 1, maxdepth - 1):
        out.append(forest)
    return out


def forests(n, maxdepth):
    if n == 0:
        return [()]
    out = []
    for first in range(1, n + 1):
        for t in shapes(first, maxdepth):
            for rest in forests(n - first, maxdepth):
                out.append((t,) + rest)
    return out


GAPS = [(), (("t", "k0"),), (("i", "k0"),), (("t", "k1"),)]


GAPS2 = [(), (("i", "k0"),)]


def instantiate(shape, depth=0, gapset=None):
    """Yield Node trees for a shape with every per-frame choice."""
    G = GAPS if gapset is None else gapset
    kids_options = [list(instantiate(c, depth + 1, gapset)) for c in shape]
    nk = len(shape)
    statuses = STATUSES + ([RBV] if depth == 0 else [])
    for addr in ("PM", "X"):
        for status in statuses:
            for gaps in itertools.product(G, repeat=nk + 1):
                for kids in itertools.product(*kids_options):
                    ops = list(gaps[0])
                    for i, k in enumerate(kids):
                        ops.append(("c", k))
                        ops.extend(gaps[i + 1])
                    yield Node(addr, status, ops)


def mode_exhaustive(faults, sizes=(1, 2, 3), gapset=None):
    addrs, keys = ["PM", "X"], ["k0", "k1"]
    bs = {"EOA": (10, {}), "PM": (0, {}), "X": (0, {})}
    n = flagged = 0
    feats = {}
    first = None
    for size in sizes:
        for shape in shapes(size, 4):
            for root in instantiate(shape, 0, gapset):
                n += 1
                r = differential(root, addrs, keys, bs, faults)
                for ft in classify(root):
                    feats[str(ft)] = feats.get(str(ft), 0) + 1
                if r is not None:
                    flagged += 1
                    if first is None:
                        first = {"result": repr(r), "program": dump(root)}
    return {"mode": "exhaustive", "sizes": list(sizes), "gaps": [list(g) for g in (gapset or GAPS)],
            "faults": sorted(faults), "cases": n, "flagged": flagged,
            "first_flag": first, "features": feats}


def dump(n):
    return {"addr": n.addr, "value": n.value, "status": n.status,
            "ops": [(op[0], dump(op[1])) if op[0] == "c" else op for op in n.ops]}


# ------------------------------------------------------------------ PoolManager-shaped flow
LOCK, COUNT, CUR, RES, DELTA = "lock", "count", "cur", "res", "delta"


def pm_op(status, late, child):
    """PM.take/settle/sync-like frame: CurrencyDelta + NonzeroDeltaCount writes, optional external
    call (token transfer or hook), then the late-TSTORE point (CurrencyReserves.resetCurrency,
    pc 2783 / NonzeroDeltaCount pc 12704)."""
    ops = [("i", DELTA), ("i", COUNT), ("t", CUR), ("t", RES)]
    if child is not None:
        ops.append(("c", child))
    if late:
        ops += [("t", CUR), ("i", COUNT)]
    return Node("PM", status, ops)


def mode_pmflow(faults, limit=None):
    addrs, keys = ["C", "PM", "T", "H"], [LOCK, COUNT, CUR, RES, DELTA]
    bs = {"EOA": (10, {}), "C": (0, {}), "PM": (0, {}), "T": (0, {}), "H": (0, {})}
    n = flagged = 0
    first = None
    feats = {}
    S5 = STATUSES + [RBV]
    for top_st, unlock_st, cb_st in itertools.product(S5, STATUSES, STATUSES):
        for nops in (1, 2):
            for op_sts in itertools.product(STATUSES, repeat=nops):
                for leafs in itertools.product([None, "T", "H"], repeat=nops):
                    for leaf_sts in itertools.product(STATUSES, repeat=nops):
                        if any(l is None and s != SUCCESS for l, s in zip(leafs, leaf_sts)):
                            continue
                        for late in itertools.product((False, True), repeat=nops):
                            for unlock_late in (False, True):
                                pmops = []
                                for i in range(nops):
                                    leaf = None
                                    if leafs[i] is not None:
                                        leaf = Node(leafs[i], leaf_sts[i],
                                                    [("t", "k" if False else DELTA), ("i", COUNT)])
                                    pmops.append(("c", pm_op(op_sts[i], late[i], leaf)))
                                cb = Node("C", cb_st, [("t", LOCK)] + pmops + [("i", DELTA)])
                                # PM.unlock: tstore(IS_UNLOCKED, true) (pc 8969), callback,
                                # read count, tstore(IS_UNLOCKED, false) (pc 9128) = late point
                                uops = [("t", LOCK), ("c", cb)]
                                if unlock_late:
                                    uops += [("t", LOCK)]
                                unlock = Node("PM", unlock_st, uops)
                                root = Node("C", top_st, [("t", DELTA), ("c", unlock), ("i", COUNT)])
                                n += 1
                                if limit is not None and n > limit:
                                    n -= 1
                                    return {"mode": "pmflow", "faults": sorted(faults), "cases": n,
                                            "flagged": flagged, "first_flag": first,
                                            "features": feats, "limit": limit}
                                r = differential(root, addrs, keys, bs, faults)
                                for ft in classify(root):
                                    feats[str(ft)] = feats.get(str(ft), 0) + 1
                                if r is not None:
                                    flagged += 1
                                    if first is None:
                                        first = {"result": repr(r), "program": dump(root)}
    return {"mode": "pmflow", "faults": sorted(faults), "cases": n, "flagged": flagged,
            "first_flag": first, "features": feats}


# ------------------------------------------------------------------ random
def rand_tree(rng, budget, depth, maxdepth):
    addr = rng.choice(["C", "PM", "T", "H"])
    statuses = STATUSES + ([RBV] if depth == 0 else [])
    status = rng.choice(statuses)
    ops = []
    nchild = 0 if depth + 1 >= maxdepth or budget[0] <= 0 else rng.choice([0, 1, 1, 2, 2, 3])
    for _ in range(rng.randint(0, 2)):
        ops.append((rng.choice("tis"), rng.choice(["k0", "k1"])))
    for _ in range(nchild):
        if budget[0] <= 0:
            break
        budget[0] -= 1
        ops.append(("c", rand_tree(rng, budget, depth + 1, maxdepth)))
        for _ in range(rng.randint(0, 2)):
            ops.append((rng.choice("tis"), rng.choice(["k0", "k1"])))
    return Node(addr, status, ops, value=rng.choice([0, 0, 1]))


def mode_random(faults, seed, count):
    rng = random.Random(seed)
    addrs, keys = ["C", "PM", "T", "H"], ["k0", "k1"]
    bs = {"EOA": (2, {}), "C": (1, {"k0": 7}), "PM": (0, {}), "T": (1, {}), "H": (0, {})}
    flagged = 0
    first = None
    feats = {}
    for _ in range(count):
        root = rand_tree(rng, [7], 0, 5)
        r = differential(root, addrs, keys, bs, faults)
        for ft in classify(root):
            feats[str(ft)] = feats.get(str(ft), 0) + 1
        if r is not None:
            flagged += 1
            if first is None:
                first = {"result": repr(r), "program": dump(root)}
    return {"mode": "random", "seed": seed, "faults": sorted(faults), "cases": count,
            "flagged": flagged, "first_flag": first, "features": feats}


def main():
    args = sys.argv[1:]
    mode = args[0]
    faults = set()
    seed, count, out = 50, 200000, None
    i = 1
    while i < len(args):
        if args[i] == "--fault":
            faults = set(args[i + 1].split(","))
            i += 2
        elif args[i] == "--seed":
            seed = int(args[i + 1]); i += 2
        elif args[i] == "--n":
            count = int(args[i + 1]); i += 2
        elif args[i] == "--out":
            out = args[i + 1]; i += 2
        else:
            raise SystemExit("bad arg " + args[i])
    if mode == "exhaustive":
        res = mode_exhaustive(faults)
    elif mode == "exhaustive4":
        res = mode_exhaustive(faults, sizes=(4,), gapset=GAPS2)
    elif mode == "pmflow":
        res = mode_pmflow(faults, count if "--n" in args else None)
    elif mode == "random":
        res = mode_random(faults, seed, count)
    else:
        raise SystemExit("mode")
    s = json.dumps(res, indent=1, sort_keys=True)
    if out:
        with open(out, "w") as fh:
            fh.write(s + "\n")
    print(json.dumps({k: res[k] for k in ("mode", "faults", "cases", "flagged")}))
    if res["first_flag"]:
        print(json.dumps(res["first_flag"])[:600])


if __name__ == "__main__":
    main()
