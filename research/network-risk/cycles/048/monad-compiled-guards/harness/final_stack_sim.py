"""Concrete simulation of Emitter::write_to_final_stack_offsets (emitter.cpp:1384-1692, monad @ 2690448babbf): the
parallel move that puts every virtual-stack element into its EVM stack slots before control leaves a basic block
(JUMP, JUMPI taken, JUMPI with a spilled fall-through, fall-through into a JUMPDEST).  The operands of every guard in
a successor block are read from these slots, so a wrong move would hand a guard the wrong operand.

The function is ported statement by statement onto a machine with 16 AVX registers, 3 general registers and the
stack memory, values being opaque tokens.  Random virtual-stack states (every location kind, duplicated elements,
elements parked in another element's final slot, dependency chains and cycles, no free AVX register, reserved
non-stack holders) are generated under the invariants of virtual_stack.cpp, and after the port runs the test checks

  * memory[i] == value of the element at stack index i, for every index min_delta..top,
  * the compile-time state is restored (the temporarily spilled element has its AVX register back and no new offset),
  * no flag-writing instruction was needed (the port only uses moves).

usage: python3 -I final_stack_sim.py [N=200000] [seed=48] [--negctl nodeps|nocycle|nospillwrite]
"""
import sys, random

NEG = sys.argv[sys.argv.index("--negctl") + 1] if "--negctl" in sys.argv else None
args = [a for a in sys.argv[1:] if not a.startswith("--") and a not in ("nodeps", "nocycle", "nospillwrite")]
N = int(args[0]) if len(args) > 0 else 200000
SEED = int(args[1]) if len(args) > 1 else 48


class Elem:
    def __init__(self, val):
        self.val = val
        self.idx = set()
        self.off = None            # stack offset
        self.moved_from = "Unknown"
        self.avx = None
        self.greg = None
        self.lit = None
        self.reserved_avx = False


class State:
    def __init__(self):
        self.mem, self.ymm, self.gpq = {}, {}, {}
        self.at = {}               # stack index -> Elem
        self.avx_owner = [None] * 16
        self.avail = set()
        self.moves = 0

    def has_free_avx(self):
        return any(o is None for o in self.avx_owner)

    def alloc_avx(self, rnd):
        free = [i for i, o in enumerate(self.avx_owner) if o is None]
        r = rnd.choice(free)        # the queue order does not matter for the values
        t = Elem(None)
        t.avx = r
        self.avx_owner[r] = t
        return t


def write_to_final_stack_offsets(S, rnd, min_delta, top_index):
    if top_index < min_delta:
        return True
    spill_elem, spill_new = None, False
    if not S.has_free_avx():
        # Stack::find_stack_elem_for_avx_reg_spill :530
        spill_elem = next(S.avx_owner[i] for i in range(16) if S.avx_owner[i] is not None and not S.avx_owner[i].reserved_avx)
        # Stack::spill_avx_reg :553
        r = spill_elem.avx
        S.avx_owner[r] = None
        spill_elem.avx = None
        spill_elem._old_avx = r
        if not (spill_elem.off is not None or spill_elem.greg is not None or spill_elem.lit is not None):
            if not S.avail:
                return "skip"          # MONAD_ASSERT(!available_stack_offsets_.empty()): not a state the stack can be in
            pref = min(spill_elem.idx) if spill_elem.idx else min_delta
            o = pref if pref in S.avail else min(S.avail)
            S.avail.discard(o)
            spill_elem.off = o
            spill_elem.moved_from = "AvxReg"
            spill_new = True
    init1 = S.alloc_avx(rnd)
    init_yx1 = init1.avx
    yx1 = init_yx1
    if spill_new and NEG != "nospillwrite":
        S.mem[spill_elem.off] = S.ymm[init_yx1]
        S.moves += 1
    dep = {}
    elems = []
    for i in range(min_delta, top_index + 1):
        d = S.at[i]
        if i != min(d.idx):
            continue
        elems.append(d)
        dep.setdefault(d, 0)
    for d in elems:
        if d.off is None:
            continue
        if d.off > top_index:
            continue
        e = S.at[d.off]
        if e is d:
            continue
        if d.avx is not None:
            continue
        dep[e] += 1
    if NEG == "nodeps":
        non_dep = list(elems)
        for e in elems:
            dep[e] = 0
    else:
        non_dep = [e for e in elems if dep[e] == 0]
    temp_x = S.alloc_avx(rnd).avx if S.has_free_avx() else None
    while non_dep:
        d = non_dep.pop()
        idxs = sorted(d.idx)
        it = 0
        if d.avx is not None:
            yx1 = d.avx
        if len(idxs) == 1 and d.off is not None and d.off == idxs[0]:
            continue
        if d.avx is None:
            if d.off is not None:
                S.ymm[yx1] = S.mem[d.off]
            elif d.lit is not None:
                S.ymm[yx1] = d.lit
            elif temp_x is not None and len(idxs) > 1:
                S.ymm[yx1] = S.gpq[d.greg]
            else:
                S.mem[idxs[0]] = S.gpq[d.greg]
                it = 1
                if it != len(idxs):
                    S.ymm[yx1] = S.mem[idxs[0]]
            S.moves += 1
        for j in idxs[it:]:
            if d.off is None or d.off != j:
                S.mem[j] = S.ymm[yx1]
                S.moves += 1
        if d.avx is None and d.off is not None:
            i = d.off
            if i > top_index:
                continue
            e = S.at[i]
            if e is d:
                continue
            if NEG == "nodeps":
                continue
            assert dep[e] > 0
            dep[e] -= 1
            if dep[e] == 0:
                non_dep.append(e)
    yx2 = yx1
    if S.has_free_avx():
        yx2 = S.alloc_avx(rnd).avx
    yx1 = init_yx1
    if yx1 == yx2:
        return "yx1 == yx2 (MONAD_DEBUG_ASSERT at :1623)" if any(dep[e] for e in elems) else True
    if NEG != "nocycle":
        for e in elems:
            if dep[e] == 0:
                continue
            cycle = []
            d = e
            while True:
                if dep[d] != 1 or d.avx is not None or d.off is None:
                    return "cycle invariant broken (MONAD_DEBUG_ASSERT at :1640-1642)"
                dep[d] = 0
                cycle.append(d)
                d = S.at[d.off]
                if d is e:
                    break
            S.ymm[yx1] = S.mem[cycle[-1].off]
            k = len(cycle)
            while k > 1:
                k -= 1
                S.ymm[yx2] = S.mem[cycle[k - 1].off]
                for i in cycle[k].idx:
                    S.mem[i] = S.ymm[yx1]
                yx1, yx2 = yx2, yx1
            for i in e.idx:
                S.mem[i] = S.ymm[yx1]
    if spill_elem is not None:
        # Stack::move_avx_reg(*init1, *spill_elem) ; remove_stack_offset
        spill_elem.avx = init1.avx
        S.avx_owner[init1.avx] = spill_elem
        if spill_new:
            S.avail.add(spill_elem.off)
            spill_elem.off = None
        if spill_elem.avx != spill_elem._old_avx:
            return "spilled element did not get its register back"
    return True


def random_state(rnd):
    S = State()
    min_delta = -rnd.randrange(0, 7)
    full_avx = rnd.random() < 0.3
    top_index = rnd.randrange(min_delta - 1, 9) if not full_avx else rnd.randrange(12, 22)
    max_delta = max(top_index + 1, 0) + rnd.randrange(0, 4)
    offsets = list(range(min_delta, max(max_delta, top_index + 1)))
    S.avail = set(offsets)
    n_idx = top_index - min_delta + 1
    elems = []
    val = [0]

    def new_elem():
        val[0] += 1
        e = Elem("v%d" % val[0])
        return e

    for i in range(min_delta, top_index + 1):
        if elems and rnd.random() < (0.25 if not full_avx else 0.1):
            e = rnd.choice(elems)           # DUP
        else:
            e = new_elem()
            elems.append(e)
        e.idx.add(i)
        S.at[i] = e
    extra = [new_elem() for _ in range(rnd.randrange(0, 3))]       # popped operands that still hold registers (dest, cond)
    free_g = [0, 1, 2]
    free_a = list(range(16))
    rnd.shuffle(free_a)
    for e in elems + extra:
        kinds = []
        on_stack = bool(e.idx)
        while not kinds:
            if rnd.random() < (0.55 if not full_avx else 0.3) and S.avail:
                kinds.append("off")
            if rnd.random() < (0.9 if full_avx else 0.35) and free_a:
                kinds.append("avx")
            if rnd.random() < 0.3 and free_g:
                kinds.append("greg")
            if rnd.random() < 0.2:
                kinds.append("lit")
            if not kinds and not S.avail and not free_a and not free_g:
                kinds.append("lit")
        if "off" in kinds:
            # an untouched block input sits in its own slot; a moved element sits in its preferred slot or in any free one
            cands = sorted(S.avail)
            own = [o for o in cands if o in e.idx]
            o = rnd.choice(own) if own and rnd.random() < 0.5 else rnd.choice(cands)
            S.avail.discard(o)
            e.off = o
            e.moved_from = rnd.choice(["Unknown", "GprReg", "AvxReg"])
            S.mem[o] = e.val
        if "avx" in kinds:
            r = free_a.pop()
            e.avx = r
            S.avx_owner[r] = e
            S.ymm[r] = e.val
            if not on_stack:
                e.reserved_avx = True
        if "greg" in kinds:
            g = free_g.pop()
            e.greg = g
            S.gpq[g] = e.val
        if "lit" in kinds:
            e.lit = e.val
    if full_avx:
        # fill the remaining AVX registers with on-stack duplicates' second locations so that none is free
        cands = [e for e in elems if e.avx is None]
        rnd.shuffle(cands)
        while free_a and cands:
            e = cands.pop()
            r = free_a.pop()
            e.avx = r
            S.avx_owner[r] = e
            S.ymm[r] = e.val
        if free_a:
            full_avx = False
    for o in offsets:
        S.mem.setdefault(o, "garbage%d" % o)
    return S, min_delta, top_index, elems + extra


def main():
    rnd = random.Random(SEED)
    bad = 0
    stats = {"cases": 0, "no_free_avx": 0, "with_cycle_or_chain_moves": 0, "aborts": 0}
    first = []
    for n in range(N):
        S, min_delta, top_index, elems = random_state(rnd)
        if not S.has_free_avx():
            if all(o.reserved_avx for o in S.avx_owner):
                continue
            stats["no_free_avx"] += 1
        want = {i: S.at[i].val for i in range(min_delta, top_index + 1)}
        before = {e: (e.avx, e.off, e.greg) for e in elems}
        r = write_to_final_stack_offsets(S, rnd, min_delta, top_index)
        if r == "skip":
            stats["aborts"] += 1
            continue
        stats["cases"] += 1
        ok = r is True
        if ok:
            ok = all(S.mem[i] == v for i, v in want.items())
            ok = ok and all(before[e] == (e.avx, e.off, e.greg) for e in elems)
        if not ok:
            bad += 1
            if len(first) < 3:
                first.append((n, r if r is not True else "wrong slot value or state not restored",
                              {i: (S.mem[i], v) for i, v in want.items() if S.mem[i] != v}))
    print({"negctl": NEG, "seed": SEED, **stats, "failures": bad, "first": first})


main()
