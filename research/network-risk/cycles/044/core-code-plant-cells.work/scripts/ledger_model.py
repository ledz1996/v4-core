"""Second method for cell unlock-close under A2 (and a cross-check of settle-subtraction under A3). It shares no code
with the forge harness. A ledger model of one unlock, written from src/PoolManager.sol lines 104-114, 279-336 and
349-378, with a native face of unit u (balanceOf = native balance // u, transfer moves amount * u wei). Breadth-first
search over every state the attacker can reach in at most DEPTH calls, with small amounts, then the question for every
reachable state in which the unlock can close (all deltas zero, line 112): does the attacker hold more value than at
the start, and can the PoolManager still pay what it owes to the honest user.
Switches model what the lines of the cell and the guard at line 356 do, so the search can be re-run without them:
  guard356  NonzeroNativeValue when value arrives while an ERC-20 is synced
  line112   the unlock closes only with all deltas zero
  line361   settle resets the synced currency
  free_dip  an extra pair of moves, dip(d) and recover(d), that lower and raise the face reading with no transfer and at
            no cost to anyone: the feature a dip and recovery needs
Usage: python3 -I ledger_model.py <depth> <out.json>"""
import sys, json, itertools
DEPTH = int(sys.argv[1]); OUT = sys.argv[2]
AMTS = (1, 2)

def explore(u, guard356=True, line112=True, line361=True, free_dip=False, depth=DEPTH):
    # state: (B, wallet, dN, dF, cN, cF, synced, reserves, forced, off)
    #   B native balance of the PoolManager in wei; wallet of the attacker in wei
    #   dN, dF deltas of the attacker in native and face; cN, cF its claims
    #   synced: 0 none (native path), 1 face; reserves: face reading stored by sync
    #   forced: wei forced in so far (uncredited inflow); off: offset of the face reading from a free dip
    honest_native, honest_face = 20, 5
    att_claims0 = 4
    B0 = honest_native + honest_face * u + att_claims0
    start = (B0, 16, 0, 0, att_claims0, 0, 0, 0, 0, 0)
    w0 = 16 + att_claims0
    def reading(B, off): return max(0, B // u - off)
    def moves(s):
        B, w, dN, dF, cN, cF, sy, res, forced, off = s
        for a in AMTS:
            if B >= a: yield ("take native %d" % a, (B - a, w + a, dN - a, dF, cN, cF, sy, res, forced, off))
            if B >= a * u: yield ("take face %d" % a, (B - a * u, w + a * u, dN, dF - a, cN, cF, sy, res, forced, off))
            # settle with value a
            if w >= a:
                if sy == 0: yield ("settle value %d" % a, (B + a, w - a, dN + a, dF, cN, cF, 0, res, forced, off))
                elif not guard356:
                    now = reading(B + a, off)
                    if now >= res: yield ("settle value %d (no guard)" % a, (B + a, w - a, dN, dF + (now - res), cN, cF, 0 if line361 else 1, res, forced, off))
                yield ("force %d" % a, (B + a, w - a, dN, dF, cN, cF, sy, res, forced + a, off))
            if w >= a * u: yield ("face transfer %d" % a, (B + a * u, w - a * u, dN, dF, cN, cF, sy, res, forced, off))
            yield ("mint native %d" % a, (B, w, dN - a, dF, cN + a, cF, sy, res, forced, off))
            yield ("mint face %d" % a, (B, w, dN, dF - a, cN, cF + a, sy, res, forced, off))
            if cN >= a: yield ("burn native %d" % a, (B, w, dN + a, dF, cN - a, cF, sy, res, forced, off))
            if cF >= a: yield ("burn face %d" % a, (B, w, dN, dF + a, cN, cF - a, sy, res, forced, off))
            if free_dip:
                yield ("dip %d" % a, (B, w, dN, dF, cN, cF, sy, res, forced, off + a))
                if off >= a: yield ("recover %d" % a, (B, w, dN, dF, cN, cF, sy, res, forced, off - a))
        yield ("sync face", (B, w, dN, dF, cN, cF, 1, reading(B, off), forced, off))
        yield ("sync native", (B, w, dN, dF, cN, cF, 0, res, forced, off))
        # settle with no value
        if sy == 0: yield ("settle", s)
        else:
            now = reading(B, off)
            if now >= res: yield ("settle", (B, w, dN, dF + (now - res), cN, cF, 0 if line361 else 1, res, forced, off))
    seen = {start: None}; frontier = [start]; closable = 0; worst = None; short = None; over = 0; gainers = 0
    for d in range(depth):
        nxt = []
        for s in frontier:
            for name, t in moves(s):
                if abs(t[2]) > 12 or abs(t[3]) > 12 or t[4] > 12 or t[5] > 12 or t[9] > 6: continue
                if t not in seen:
                    seen[t] = (s, name); nxt.append(t)
        frontier = nxt
    for s in seen:
        B, w, dN, dF, cN, cF, sy, res, forced, off = s
        if line112 and (dN != 0 or dF != 0): continue
        if off != 0: continue  # the reading is back where transfers put it
        closable += 1
        # a state with open deltas is reachable as an end state only when line 112 is gone; an unpaid debt is then
        # simply not paid, and a credit is worth nothing after the unlock
        gain = (w + cN + cF * u) - w0
        owed = honest_native + honest_face * u + cN + cF * u
        shortfall = owed - B
        if gain > 0: gainers += 1
        if gain > (u - 1) * forced: over += 1
        if worst is None or gain > worst[0]: worst = (gain, s)
        if short is None or shortfall > short[0]: short = (shortfall, s)
    def path(s):
        p = []
        while seen[s] is not None:
            s, name = seen[s]; p.append(name)
        return p[::-1]
    return {"unit": u, "guard356": guard356, "line112": line112, "line361": line361, "freeDip": free_dip, "depth": depth,
            "statesReached": len(seen), "statesWhereTheUnlockCloses": closable,
            "closableStatesWithAGain": gainers, "closableStatesWithGainAboveUnitLess1TimesForcedWei": over, "largestAttackerGainWei": worst[0], "pathToLargestGain": path(worst[1]), "forcedWeiOnThatPath": worst[1][8],
            "largestShortfallOfThePoolManagerWei": short[0], "pathToLargestShortfall": path(short[1])}

runs = []
for u in (1, 4):
    runs.append(explore(u))
    runs.append(explore(u, guard356=False))
    runs.append(explore(u, line112=False))
    runs.append(explore(u, line361=False))
    runs.append(explore(u, free_dip=True))
json.dump(runs, open(OUT, "w"), indent=1)
for r in runs:
    print("unit", r["unit"], "guard356", r["guard356"], "line112", r["line112"], "line361", r["line361"], "freeDip", r["freeDip"],
          "| states", r["statesReached"], "closable", r["statesWhereTheUnlockCloses"], "gainers", r["closableStatesWithAGain"], "above (u-1)*forced", r["closableStatesWithGainAboveUnitLess1TimesForcedWei"], "| largest gain", r["largestAttackerGainWei"],
          "forced", r["forcedWeiOnThatPath"], r["pathToLargestGain"], "| largest shortfall", r["largestShortfallOfThePoolManagerWei"])
