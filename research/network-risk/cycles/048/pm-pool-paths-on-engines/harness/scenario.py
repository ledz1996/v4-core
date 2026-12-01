"""cycle 048 / pm-pool-paths-on-engines: the script run inside the one eth_call, its encoding for PoolDriver.sol,
the storage and transient slots read by each snapshot, and the exact-integer expected digest (spec_pool.py).

The expected digest is computed without any EVM. The anvil answer is a second reference.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spec_pool import (Pool, Revert, poolId, mapSlot, posKey, sqrtAtTick, tickAtSqrt, U, MIN_TICK, MAX_TICK,
                       MIN_SQRT, MAX_SQRT)

# fixed scratch addresses (state override). PM: CREATE address of the scratch deployer at nonce 0 (its runtime
# embeds its own address through the NoDelegateCall immutable).
PM = 0x9c4cb33a7cb115b64415e5c7f2823c2603c4bebb
TA = 0x7a0000000000000000000000000000000000c048
TB = 0x7b0000000000000000000000000000000000c048
DRV = 0xd00000000000000000000000000000000000c048
HLP = 0xe00000000000000000000000000000000000c048
OWNER = 0x00000000000000000000000000000000000a0048
CALLER = 0x00000000000000000000000000000000000c0048
NATIVE_START = {PM: 10 ** 21, DRV: 1 << 126, HLP: 1 << 126}
CURS = [0, TA, TB]
KEYS = [(0, TA, 3000, 1), (TA, TB, 500, 60), (TA, TB, 10000, 32767)]

LOCK = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23
COUNT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b
RES = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95
CUR = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9

SALT2 = 0xabc0000000000000000000000000000000000000000000000000000000000def
SALT6 = 7
L1 = 1 << 100  # >= 2^96: numerator1 = L<<96 >= 2^192, so the swap-loop MULMOD moduli reach 2^192 and above

# ticks and bitmap words read in every snapshot (initialized or not)
TICKS = {0: [-887272, -300, -100, 300, 3748, 887272, 255, 256],
         1: [-887220, -120, 12540, 887220, 60],
         2: [-884709, 884709, 32767]}
WORDS = {0: [-3466, -2, -1, 0, 1, 2, 7, 14, 15, 3465], 1: [-58, -1, 0, 57], 2: [-1, 0]}
POSITIONS = [  # (pool, owner, lo, up, salt)
    (0, DRV, -300, 300, 0),
    (0, HLP, -100, 3748, SALT2),
    (0, DRV, -887272, 887272, 0),
    (1, DRV, -887220, 887220, 0),
    (1, HLP, -120, 12540, 0),
    (2, DRV, -884709, 884709, SALT6),
]
LIQ = [L1, 3 * 10 ** 29, 10 ** 24, 2 * 10 ** 27, 10 ** 28, 10 ** 22]
INIT_PRICES = [1 << 96, 80020444139407180969479389839, 56022770974786139918731938227]
PFEE = (1000 << 12) | 250  # pool 1: 0.1% of input oneForZero, 0.025% zeroForOne


def sqrt_between(t):
    """a price strictly inside tick t (not on a tick boundary)"""
    return (sqrtAtTick(t) + sqrtAtTick(t + 1)) // 2


def ops():
    o = []
    S = lambda tag: o.append(("SNAP", tag))
    for p in range(3):
        o.append(("INIT", p, INIT_PRICES[p]))
    o.append(("PFEE", 1, PFEE))
    S(1)
    for i, (p, ow, lo, up, salt) in enumerate(POSITIONS):
        o.append(("ML", 0 if ow == DRV else 1, p, lo, up, LIQ[i], salt))
        if ow == DRV:
            o.append(("SETTLE",))
    S(2)
    # pool 0, tick spacing 1, native: oneForZero exact-in from tick 0 across 300 and 3748 and the empty words 2..13
    o += [("SWAP", 0, 0, -81_230_557_000_000_000_000_000_000_000, MAX_SQRT - 1), ("SETTLE",)]
    S(3)
    # ERC-6909: keep part of the next output as claims
    # zeroForOne exact-out back across 3748, 300, -100 into [-300,-100]
    o += [("SWAP", 0, 1, 91_891_490_000_000_000_000_000_000_000, MIN_SQRT + 1), ("MINT", 1, 10 ** 24), ("SETTLE",)]
    S(4)
    # zeroForOne exact-in inside [-300,-100] (L >= 2^96: 512-bit mulDiv, reciprocal MULMOD, repeated moduli)
    o += [("SWAP", 0, 1, -3_000_000_000_000_000_000_000_000, MIN_SQRT + 1), ("SETTLE",)]
    # oneForZero exact-out inside the same range (getNextSqrtPriceFromAmount0RoundingUp, subtract)
    o += [("SWAP", 0, 0, 2_000_000_000_000_000_000_000_000, MAX_SQRT - 1), ("SETTLE",)]
    # two more of each with other amounts: further distinct moduli >= 2^192 in the same call
    o += [("SWAP", 0, 1, -1_700_000_000_000_000_000_000_001, MIN_SQRT + 1), ("SWAP", 0, 0, 900_000_000_000_000_000_000_003, MAX_SQRT - 1)]
    o += [("SWAP", 0, 1, -2_300_000_000_000_000_000_000_007, MIN_SQRT + 1), ("SWAP", 0, 0, 1_100_000_000_000_000_000_000_009, MAX_SQRT - 1), ("SETTLE",)]
    # to the price limit (not a tick boundary)
    o += [("SWAP", 0, 1, -(10 ** 29), sqrt_between(-260)), ("SETTLE",)]
    S(5)
    # to a limit that is exactly an initialized tick (300, upper tick of position 0): the pool ends with tick == 300,
    # so the later poke and removal of position 0 take the `tickCurrent >= tickUpper` branch of Pool.sol:501
    o += [("SWAP", 0, 0, -(10 ** 29), sqrtAtTick(300)), ("SETTLE",)]
    # pool 1 (protocol fee): both directions, exact-in and exact-out, across -120 and 12540
    o += [("SWAP", 1, 1, -199_136_000_000_000_000_000_000_000, MIN_SQRT + 1), ("SETTLE",)]
    o += [("SWAP", 1, 0, 5_678_182_000_000_000_000_000_000_000, MAX_SQRT - 1), ("SETTLE",)]
    o += [("SWAP", 1, 1, 6_294_323_000_000_000_000_000_000_000, MIN_SQRT + 1), ("SETTLE",)]
    o += [("SWAP", 1, 0, -(10 ** 27), sqrt_between(12600)), ("SETTLE",)]
    # pool 2 (tick spacing 32767)
    o += [("SWAP", 2, 0, -(10 ** 23), MAX_SQRT - 1), ("SETTLE",)]
    o += [("SWAP", 2, 1, 5 * 10 ** 21, MIN_SQRT + 1), ("SETTLE",)]
    S(6)
    o += [("DONATE", 0, 10 ** 22, 3 * 10 ** 22), ("DONATE", 1, 0, 10 ** 21), ("SETTLE",)]
    S(7)
    # poke (zero liquidity delta) collects fees
    for i, (p, ow, lo, up, salt) in enumerate(POSITIONS):
        o.append(("ML", 0 if ow == DRV else 1, p, lo, up, 0, salt))
    o.append(("SETTLE",))
    S(8)
    # remove everything
    for i, (p, ow, lo, up, salt) in enumerate(POSITIONS):
        o.append(("ML", 0 if ow == DRV else 1, p, lo, up, -LIQ[i], salt))
    o.append(("BURN", 1, 4 * 10 ** 23))
    o.append(("SETTLE",))
    S(9)
    o += [("COLLECT", 1), ("COLLECT", 2), ("COLLECT", 0)]
    S(10)
    return o


# ------------------------------------------------------------------ encoding
def _b(n, v):
    return (v % (1 << (8 * n))).to_bytes(n, "big")


def encode(o):
    out = b""
    for op in o:
        k = op[0]
        if k == "INIT":
            out += b"\x01" + _b(1, op[1]) + _b(20, op[2])
        elif k == "PFEE":
            out += b"\x02" + _b(1, op[1]) + _b(3, op[2])
        elif k == "ML":
            out += b"\x03" + _b(1, op[1]) + _b(1, op[2]) + _b(3, op[3]) + _b(3, op[4]) + _b(16, op[5]) + _b(32, op[6])
        elif k == "SWAP":
            out += b"\x04" + _b(1, op[1]) + _b(1, op[2]) + _b(16, op[3]) + _b(20, op[4])
        elif k == "DONATE":
            out += b"\x05" + _b(1, op[1]) + _b(16, op[2]) + _b(16, op[3])
        elif k == "MINT":
            out += b"\x06" + _b(1, op[1]) + _b(16, op[2])
        elif k == "BURN":
            out += b"\x07" + _b(1, op[1]) + _b(16, op[2])
        elif k == "SNAP":
            out += b"\x08" + _b(2, op[1])
        elif k == "SETTLE":
            out += b"\x09"
        elif k == "COLLECT":
            out += b"\x0a" + _b(1, op[1])
    return out


# ------------------------------------------------------------------ slots
def slot_list():
    """(label, slot) for every storage word in a snapshot; slots are keccak-derived here, in Python"""
    L = [("owner", 0), ("protocolFeeController", 2)]
    for c in range(3):
        L.append(("protocolFeesAccrued[c%d]" % c, mapSlot(CURS[c], 1)))
    for c in range(3):
        L.append(("erc6909.balanceOf[driver][c%d]" % c, mapSlot(CURS[c], mapSlot(DRV, 4))))
    for p in range(3):
        base = mapSlot(poolId(*KEYS[p]), 6)
        L += [("P%d.slot0" % p, base), ("P%d.feeGrowthGlobal0" % p, base + 1), ("P%d.feeGrowthGlobal1" % p, base + 2),
              ("P%d.liquidity" % p, base + 3)]
        for t in TICKS[p]:
            s = mapSlot(t, base + 4)
            L += [("P%d.tick[%d].gross|net" % (p, t), s), ("P%d.tick[%d].fgo0" % (p, t), s + 1),
                  ("P%d.tick[%d].fgo1" % (p, t), s + 2)]
        for w in WORDS[p]:
            L.append(("P%d.bitmap[%d]" % (p, w), mapSlot(w, base + 5)))
        for i, (pp, ow, lo, up, salt) in enumerate(POSITIONS):
            if pp != p:
                continue
            s = mapSlot(int.from_bytes(posKey(ow, lo, up, salt), "big"), base + 6)
            L += [("P%d.pos%d.liquidity" % (p, i), s), ("P%d.pos%d.fgi0Last" % (p, i), s + 1),
                  ("P%d.pos%d.fgi1Last" % (p, i), s + 2)]
    return L


def tslot_list():
    L = [("t.lock", LOCK), ("t.nonzeroDeltaCount", COUNT), ("t.syncedReserves", RES), ("t.syncedCurrency", CUR)]
    for who, nm in ((DRV, "driver"), (HLP, "helper")):
        for c in range(3):
            from keccak import keccak256
            L.append(("t.delta[%s][c%d]" % (nm, c), int.from_bytes(keccak256(_b(32, who) + _b(32, CURS[c])), "big")))
    return L


BAL_LABELS = ["%s.%s" % (w, c) for w in ("pm", "driver", "helper") for c in ("native", "tA", "tB")] + \
             ["erc6909(driver,c%d)" % c for c in range(3)]


# ------------------------------------------------------------------ exact-integer model of the PoolManager run
def bd(a0, a1):
    return ((a0 << 128) | (a1 & ((1 << 128) - 1))) % U


class Model:
    def __init__(self, mutate=None):
        self.pools = [Pool(*KEYS[p]) for p in range(3)]
        if mutate:
            mutate(self)
        self.delta = {}
        self.t = {"lock": 1, "count": 0, "res": 0, "cur": 0}
        self.bal = {}
        for who in (PM, DRV, HLP):
            self.bal[(who, 0)] = NATIVE_START[who]
        for c in (TA, TB):
            self.bal[(DRV, c)] = 1 << 126
            self.bal[(HLP, c)] = 1 << 126
            self.bal[(PM, c)] = 10 ** 21
        self.claims = {0: 0, TA: 0, TB: 0}
        self.pfa = {0: 0, TA: 0, TB: 0}
        self.words, self.labels = [], []
        self.trace = []

    def acc(self, cur, d, who):
        if d == 0:
            return
        prev = self.delta.get((who, cur), 0)
        nxt = prev + d
        assert -(1 << 255) <= nxt < (1 << 255)
        self.delta[(who, cur)] = nxt
        if nxt == 0:
            self.t["count"] -= 1
        elif prev == 0:
            self.t["count"] += 1

    def accPool(self, p, d, who):
        k = KEYS[p]
        self.acc(k[0], d[0], who)
        self.acc(k[1], d[1], who)

    def mv(self, cur, frm, to, a):
        assert self.bal.get((frm, cur), 0) >= a, "balance"
        self.bal[(frm, cur)] = self.bal.get((frm, cur), 0) - a
        self.bal[(to, cur)] = self.bal.get((to, cur), 0) + a

    def square(self, who, cur):
        d = self.delta.get((who, cur), 0)
        if d < 0:
            # sync
            if cur == 0:
                self.t["cur"] = 0
            else:
                self.t["cur"], self.t["res"] = cur, self.bal[(PM, cur)]
            self.mv(cur, who, PM, -d)
            if cur == 0:
                paid = -d
            else:
                paid = self.bal[(PM, cur)] - self.t["res"]
                self.t["cur"] = 0
            self.acc(cur, paid, who)
        elif d > 0:
            self.acc(cur, -d, who)
            self.mv(cur, PM, who, d)
        return d

    def push(self, lab, v):
        self.labels.append(lab)
        self.words.append(v % U)

    def snap(self, tag, slots, tslots):
        self.push("snap %d" % tag, 0x5A5A0000 + tag)
        for lab, s in slots:
            self.push("snap %d %s" % (tag, lab), self.read_slot(lab))
        for lab, s in tslots:
            self.push("snap %d %s" % (tag, lab), self.read_t(lab))
        for who in (PM, DRV, HLP):
            for c in (0, TA, TB):
                self.push("snap %d bal" % tag, self.bal.get((who, c), 0))
        for c in (0, TA, TB):
            self.push("snap %d claims" % tag, self.claims[c])
        n = 9 + 3
        for j in range(n):
            self.labels[-n + j] = "snap %d %s" % (tag, BAL_LABELS[j])

    def read_t(self, lab):
        if lab == "t.lock":
            return self.t["lock"]
        if lab == "t.nonzeroDeltaCount":
            return self.t["count"]
        if lab == "t.syncedReserves":
            return self.t["res"]
        if lab == "t.syncedCurrency":
            return self.t["cur"]
        who = DRV if "driver" in lab else HLP
        c = CURS[int(lab[-2])]
        return self.delta.get((who, c), 0)

    def read_slot(self, lab):
        if lab == "owner":
            return OWNER
        if lab == "protocolFeeController":
            return DRV
        if lab.startswith("protocolFeesAccrued"):
            return self.pfa[CURS[int(lab[-2])]]
        if lab.startswith("erc6909"):
            return self.claims[CURS[int(lab[-2])]]
        p = int(lab[1])
        P = self.pools[p]
        f = lab.split(".", 1)[1]
        if f == "slot0":
            return P.slot0()
        if f == "feeGrowthGlobal0":
            return P.fg0
        if f == "feeGrowthGlobal1":
            return P.fg1
        if f == "liquidity":
            return P.L
        if f.startswith("tick["):
            t = int(f[5:f.index("]")])
            info = P.ticks.get(t, [0, 0, 0, 0])
            part = f.split(".")[1]
            if part == "gross|net":
                return (info[0] | ((info[1] % (1 << 128)) << 128)) % U
            return info[2] if part == "fgo0" else info[3]
        if f.startswith("bitmap["):
            return P.bm.get(int(f[7:-1]), 0)
        if f.startswith("pos"):
            i = int(f[3:f.index(".")])
            _, ow, lo, up, salt = POSITIONS[i]
            st = P.pos.get(posKey(ow, lo, up, salt), [0, 0, 0])
            part = f.split(".")[1]
            return {"liquidity": st[0], "fgi0Last": st[1], "fgi1Last": st[2]}[part]
        raise KeyError(lab)

    def run(self, o):
        slots, tslots = slot_list(), tslot_list()
        for idx, op in enumerate(o):
            k = op[0]
            code = {"INIT": 1, "PFEE": 2, "ML": 3, "SWAP": 4, "DONATE": 5, "MINT": 6, "BURN": 7, "SNAP": 8,
                    "SETTLE": 9, "COLLECT": 10}[k]
            self.push("op%d %s" % (idx, k), 0xC0DE0000 + code)
            L = lambda f: "op%d %s %s" % (idx, k, f)
            try:
                if k == "INIT":
                    t = self.pools[op[1]].initialize(op[2])
                    self.push(L("ok"), 1)
                    self.push(L("tick"), t)
                elif k == "PFEE":
                    P = self.pools[op[1]]
                    P.pfee = op[2]
                    self.push(L("ok"), 1)
                elif k == "ML":
                    who = DRV if op[1] == 0 else HLP
                    P = self.pools[op[2]]
                    d, fee = P.modify(who, op[3], op[4], op[5], op[6])
                    cd = (d[0] + fee[0], d[1] + fee[1])
                    for x in cd:
                        assert -(1 << 127) <= x < (1 << 127)
                    self.accPool(op[2], cd, who)
                    if who == HLP:
                        self.square(HLP, KEYS[op[2]][0])
                        self.square(HLP, KEYS[op[2]][1])
                    self.push(L("ok"), 1)
                    self.push(L("callerDelta"), bd(*cd))
                    self.push(L("feesAccrued"), bd(*fee))
                    self.trace.append((idx, k, op[1:], cd, fee))
                elif k == "SWAP":
                    P = self.pools[op[1]]
                    d, toProto, swapFee = P.swap(op[2] == 1, op[3], op[4])
                    if toProto:
                        cin = KEYS[op[1]][0] if op[2] == 1 else KEYS[op[1]][1]
                        self.pfa[cin] += toProto
                    self.accPool(op[1], d, DRV)
                    self.push(L("ok"), 1)
                    self.push(L("delta"), bd(*d))
                    self.trace.append((idx, k, op[1:], d, toProto, P.tick, [(s[0], s[1]) for s in P.lastSteps]))
                elif k == "DONATE":
                    d = self.pools[op[1]].donate(op[2], op[3])
                    self.accPool(op[1], d, DRV)
                    self.push(L("ok"), 1)
                    self.push(L("delta"), bd(*d))
                elif k == "MINT":
                    c = CURS[op[1]]
                    self.acc(c, -op[2], DRV)
                    self.claims[c] += op[2]
                    self.push(L("ok"), 1)
                elif k == "BURN":
                    c = CURS[op[1]]
                    self.acc(c, op[2], DRV)
                    assert self.claims[c] >= op[2]
                    self.claims[c] -= op[2]
                    self.push(L("ok"), 1)
                elif k == "SNAP":
                    self.snap(op[1], slots, tslots)
                elif k == "SETTLE":
                    for j, c in enumerate(CURS):
                        self.push(L("deltaBefore c%d" % j), self.square(DRV, c))
                elif k == "COLLECT":
                    c = CURS[op[1]]
                    a = self.pfa[c]
                    self.pfa[c] = 0
                    self.mv(c, PM, DRV, a)
                    self.push(L("ok"), 1)
                    self.push(L("amount"), a)
            except Revert as e:
                raise SystemExit("model: op %d %s reverted: %s" % (idx, op, e))
        assert self.t["count"] == 0, "model: unsettled deltas %s" % self.delta
        self.push("end openDeltas", 0xE0D00000)
        return self.words, self.labels


def expected(mutate=None):
    m = Model(mutate)
    w, l = m.run(ops())
    return m, w, l


if __name__ == "__main__":
    m, w, l = expected()
    print("digest words:", len(w))
    for tr in m.trace:
        print(tr)
    for p, P in enumerate(m.pools):
        print("pool", p, "tick", P.tick, "L", P.L, "fg", P.fg0, P.fg1)
    print("protocolFees", m.pfa)
