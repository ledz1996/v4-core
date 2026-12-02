"""Enumerate blocks of 2-3 PoolManager-shaped transactions, run them through the Monad
optimistic-execution port (execute on a stale view, can_merge, merge, retry) and compare the
merged world with serial execution.

Optimistic schedule model.  In Monad the first execution of transaction i reads the shared
BlockState while transactions 0..i-1 are being merged (ET:458-471: execute_impl2 runs before
prev_.get_future().wait()).  BlockState only changes at merges, so a schedule is fully
described by, for every BlockState read that transaction i's first execution makes (read_account
BS:58, read_storage BS:80), the number p of earlier transactions already merged at that moment:
0 <= p <= i, nondecreasing over the reads of one transaction.  The enumeration explores every
such vector (DFS over reads; a read with a single possible p is not a branch).  p = 0 for all
reads is "execute on the block-start state" from the brief; the other vectors cover
executions that straddle merges.

usage: python3 -I enumerate_blocks.py MODE [--relaxed 0|1] [--fault F] [--len 2|3|23]
                                         [--out FILE] [--limit N]
MODE: main | aux
"""

import argparse
import itertools
import json
import sys
import time
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import monad_merge_port as M
from monad_merge_port import Account, BlockState, MonadAssert, execute_transaction
import pm_programs as G
from pm_programs import P, T, N, TID

EOA = lambda b: Account(b, 0, M.NULL_HASH, (0, 0))
CON = lambda b, c: Account(b, 1, c, (0, 0))
CB = "COINBASE"


def genesis():
    accts = {
        "EA": EOA(100), "EB": EOA(100), "EC": EOA(100),
        "RA": CON(0, "router"), "RB": CON(0, "router"), "RC": CON(0, "router"),
        P: CON(15, "pm"), T: CON(0, "erc20"),
        "OBS": CON(0, "observer"), "W": CON(6, "wallet"), CB: EOA(1),
    }
    stor = {
        (P, ("bal", "RA", N)): 10, (P, ("bal", "RB", N)): 5, (P, ("bal", "RA", TID)): 7,
        (P, ("allow", "RA", "RB", N)): 6,
        (T, ("bal", P)): 7,
    }
    return accts, stor


def U(router, steps):
    return G.router_entry(router, G.call_pm(router, 0, G.pm_unlock(router, steps)))


def menu_main():
    return {
        "btA_N6": ("EA", "RA", 0, U("RA", [(0, G.pm_burn("RA", "RA", N, 6)), (0, G.pm_take("RA", N, "EA", 6))])),
        "btA_N5": ("EA", "RA", 0, U("RA", [(0, G.pm_burn("RA", "RA", N, 5)), (0, G.pm_take("RA", N, "EA", 5))])),
        "btA_T7": ("EA", "RA", 0, U("RA", [(0, G.pm_burn("RA", "RA", TID, 7)), (0, G.pm_take("RA", TID, "EA", 7))])),
        "btB_N5": ("EB", "RB", 0, U("RB", [(0, G.pm_burn("RB", "RB", N, 5)), (0, G.pm_take("RB", N, "EB", 5))])),
        "btB_fromA_N6": ("EB", "RB", 0, U("RB", [(0, G.pm_burn("RB", "RA", N, 6)), (0, G.pm_take("RB", N, "EB", 6))])),
        "trA_N8": ("EA", "RA", 0, G.router_entry("RA", G.call_pm("RA", 0, G.pm_transfer("RA", "RC", N, 8)))),
        "tfB_A_N6": ("EB", "RB", 0, G.router_entry("RB", G.call_pm("RB", 0, G.pm_transferFrom("RB", "RA", "RB", N, 6)))),
        "mintB_N4": ("EB", "RB", 4, U("RB", [(4, G.pm_settle("RB", 4)), (0, G.pm_mint("RB", "RB", N, 4))])),
        "stC_N3": ("EC", "RC", 3, U("RC", [(3, G.pm_settle("RC", 3)), (0, G.pm_take("RC", N, "EB", 3))])),
    }


def menu_aux():
    m = {
        "obs": ("EC", "OBS", 0, G.observer_reads_pm_balance("OBS")),
        "payA5": ("EA", "W", 0, G.wallet_pay("W", "EA", 5)),
        "payB5": ("EB", "W", 0, G.wallet_pay("W", "EB", 5)),
    }
    mm = menu_main()
    for k in ("mintB_N4", "btA_N6", "stC_N3"):
        m[k] = mm[k]
    return m


def mk_txs(names, menu):
    nonces = {}
    txs = []
    for n in names:
        s, to, v, body = menu[n]
        txs.append(dict(name=n, sender=s, to=to, value=v, body=body, nonce=nonces.get(s, 0)))
        nonces[s] = nonces.get(s, 0) + 1
    return txs


class NeedChoice(Exception):
    def __init__(self, lo, hi):
        self.lo, self.hi = lo, hi


class Router:
    """BlockState as seen by transaction i's first execution: each read goes to the snapshot
    after p merges, p taken from the schedule vector."""

    def __init__(self, snaps, i, choices, pos):
        self.snaps, self.i, self.choices, self.pos = snaps, i, choices, pos
        self.last = 0

    def _pick(self):
        lo, hi = self.last, self.i
        k = self.pos[0]
        if lo == hi:
            c = lo
        elif k < len(self.choices):
            c = self.choices[k]
            self.pos[0] += 1
        else:
            raise NeedChoice(lo, hi)
        assert lo <= c <= hi
        self.last = c
        return self.snaps[c]

    def read_account(self, a):
        return self._pick().read_account(a)

    def read_storage(self, a, inc, k):
        return self._pick().read_storage(a, inc, k)


def world_norm(accts, stor):
    a = {k: (v.balance, v.nonce) for k, v in accts.items() if v is not None and not M.is_dead(v)}
    s = {k: v for k, v in stor.items() if v != 0}
    return a, s


def run_serial(names, menu):
    accts, stor = genesis()
    ref = G.RefHost(accts, stor)
    sts = [ref.run_tx(tx) for tx in mk_txs(names, menu)]
    return sts, ref.world()


def run_monad(names, menu, choices, relaxed, faults):
    accts, stor = genesis()
    live = BlockState(accts, stor, faults)
    snaps = [live.snapshot()]
    pos = [0]
    sts, retries = [], []
    for i, tx in enumerate(mk_txs(names, menu)):
        r = Router(snaps, i, choices, pos)
        st, retried = execute_transaction(tx, i, r, live, relaxed, faults, CB)
        sts.append(st)
        retries.append(retried)
        snaps.append(live.snapshot())
    return sts, retries, world_norm(*live.world())


def invariant_view(world):
    a, s = world
    claimsN = sum(v for (addr, k), v in s.items() if addr == P and k[0] == "bal" and k[2] == N)
    claimsT = sum(v for (addr, k), v in s.items() if addr == P and k[0] == "bal" and k[2] == TID)
    return dict(pm_native=a.get(P, (0, 0))[0], claims_native=claimsN,
                pm_token=s.get((T, ("bal", P)), 0), claims_token=claimsT)


def explore(names, menu, relaxed, faults, limit):
    ser_sts, ser_world = run_serial(names, menu)
    stack = [[]]
    n = 0
    bad = []
    nretry = 0
    while stack:
        ch = stack.pop()
        try:
            sts, retries, world = run_monad(names, menu, ch, relaxed, faults)
        except NeedChoice as e:
            for c in range(e.hi, e.lo - 1, -1):
                stack.append(ch + [c])
            continue
        except MonadAssert as e:
            n += 1
            bad.append(dict(block=names, schedule=ch, kind="monad_assert", what=str(e)))
            continue
        n += 1
        nretry += sum(retries)
        if sts != ser_sts or world != ser_world:
            bad.append(dict(block=names, schedule=ch, kind="diverge", monad_status=sts,
                            serial_status=ser_sts, retries=retries,
                            monad=invariant_view(world), serial=invariant_view(ser_world),
                            diff=_diff(world, ser_world)))
        if limit and len(bad) >= limit:
            break
    return n, nretry, bad


def _diff(w1, w2):
    out = []
    for idx, nm in ((0, "account"), (1, "storage")):
        for k in sorted(set(w1[idx]) | set(w2[idx]), key=repr):
            if w1[idx].get(k) != w2[idx].get(k):
                out.append([nm, repr(k), repr(w1[idx].get(k)), repr(w2[idx].get(k))])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["main", "aux"])
    ap.add_argument("--relaxed", type=int, default=0)
    ap.add_argument("--fault", action="append", default=[])
    ap.add_argument("--len", default="23")
    ap.add_argument("--out")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--stop-first", action="store_true")
    a = ap.parse_args()
    menu = menu_main() if a.mode == "main" else menu_aux()
    faults = frozenset(a.fault)
    M.TRACE = set()
    lens = [int(c) for c in a.len]
    t0 = time.time()
    tot = dict(blocks=0, schedules=0, retries=0, divergent_schedules=0, divergent_blocks=0)
    examples = []
    for L in lens:
        for names in itertools.product(sorted(menu), repeat=L):
            n, nr, bad = explore(list(names), menu, bool(a.relaxed), faults, 3 if a.stop_first else 0)
            tot["blocks"] += 1
            tot["schedules"] += n
            tot["retries"] += nr
            if bad:
                tot["divergent_schedules"] += len(bad)
                tot["divergent_blocks"] += 1
                if len(examples) < 5:
                    examples.append(bad[0])
            if a.stop_first and bad:
                break
            if a.limit and tot["blocks"] >= a.limit:
                break
        if a.stop_first and examples:
            break
    res = dict(mode=a.mode, relaxed=a.relaxed, faults=sorted(faults), lens=lens, totals=tot,
               examples=examples, seconds=round(time.time() - t0, 1),
               branch_coverage=sorted([list(x) for x in M.TRACE]))
    print(json.dumps({k: v for k, v in res.items() if k != "branch_coverage"}, indent=1, default=str))
    if a.out:
        with open(a.out, "w") as f:
            json.dump(res, f, indent=1, default=str)


if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    main()
