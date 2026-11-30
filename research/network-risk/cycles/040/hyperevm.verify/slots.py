"""Derive the PoolManager storage slots that can be nonzero from the storage layout in src/ and the contract's own events.
Layout (declaration order, base contracts first): Owned.owner 0 (lib/solmate/src/auth/Owned.sol:17), ProtocolFees.protocolFeesAccrued 1
and protocolFeeController 2 (src/ProtocolFees.sol:21,24), ERC6909.isOperator 3, balanceOf 4, allowance 5 (src/ERC6909.sol:15-19),
PoolManager._pools 6 (src/PoolManager.sol:93). Pool.State: slot0, feeGrowthGlobal0, feeGrowthGlobal1, liquidity, ticks, tickBitmap,
positions (src/libraries/Pool.sol:83-91). No trace is used."""
import json
from vk import keccak
T = {"init": "0xdd466e674ea557f56295e2d0218a125ea4b4f0f6f3307b95f85e6110838d6438", "mod": "0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec",
     "swap": "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f", "donate": "0x29ef05caaff9404b7cb6d1c0e9bbae9eaa7ab2541feba1a9c4248594c08156cb",
     "xfer": "0x1b3d7edb2e9c0b0e7c525b20aaaef0f5940d2ed71663c7d39266ecafac728859", "op": "0xceb576d9f15e4e200fdb5096d64d5dfd667e16def20c1eefd14256d8e3faa267",
     "appr": "0xb3fd5071835887567a0671151121894ddccc2842f1d10bedad13e0d17cace9a7", "pfee": "0xe9c42593e71f84403b84352cd168d693e2c9fcd1fdbcc3feb21d92b43e6696f9",
     "pfc": "0xb4bd8ef53df690b9943d3318996006dbb82a25f54719d8c8035b516a2a5b8acc", "own": "0x8be0079c531659141344cd1fd0a4f28419497f9722a3daafe3b4186f6b6457e0"}
def w(x): return (x % (1 << 256)).to_bytes(32, "big")
def h2i(s): return int(s, 16)
def sgn(x, bits=256): return x - (1 << bits) if x >> (bits - 1) else x
def mapslot(key32: bytes, base: int) -> int: return int.from_bytes(keccak(key32 + w(base)), "big")
def words(data): 
    b = bytes.fromhex(data[2:]); return [int.from_bytes(b[i:i + 32], "big") for i in range(0, len(b), 32)]
def build(logs):
    """returns (slots: dict slot->label, model: dict with pools, positions, claims)"""
    slots = {0: ("owner",), 2: ("controller",)}
    pools = {}; positions = {}; claims = {}; unknown = 0
    for l in logs:
        t0 = l["topics"][0]; d = words(l["data"])
        if t0 == T["init"]:
            pid = h2i(l["topics"][1]); c0 = h2i(l["topics"][2]); c1 = h2i(l["topics"][3])
            pools[pid] = {"c0": c0, "c1": c1, "fee": d[0], "tickSpacing": sgn(d[1]), "hooks": d[2], "ticks": set(), "block": h2i(l["blockNumber"])}
        elif t0 == T["mod"]:
            pid = h2i(l["topics"][1]); owner = h2i(l["topics"][2]); tl, tu, dl, salt = sgn(d[0]), sgn(d[1]), sgn(d[2]), d[3]
            pools[pid]["ticks"] |= {tl, tu}
            k = (pid, owner, tl, tu, salt); positions[k] = positions.get(k, 0) + dl
        elif t0 == T["xfer"]:
            frm = h2i(l["topics"][1]); to = h2i(l["topics"][2]); cid = h2i(l["topics"][3]); amt = d[1]
            claims[(frm, cid)] = claims.get((frm, cid), 0) - amt; claims[(to, cid)] = claims.get((to, cid), 0) + amt
        elif t0 == T["op"]:
            o = h2i(l["topics"][1]); op = h2i(l["topics"][2])
            slots[mapslot(w(op), mapslot(w(o), 3))] = ("isOperator", o, op)
        elif t0 == T["appr"]:
            o = h2i(l["topics"][1]); sp = h2i(l["topics"][2]); cid = h2i(l["topics"][3])
            slots[mapslot(w(cid), mapslot(w(sp), mapslot(w(o), 5)))] = ("allowance", o, sp, cid)
        elif t0 in (T["swap"], T["donate"], T["pfee"], T["pfc"], T["own"]): pass
        else: unknown += 1
    curs = set()
    for pid, p in pools.items():
        base = mapslot(w(pid), 6); p["base"] = base
        for i, n in enumerate(("slot0", "feeGrowthGlobal0", "feeGrowthGlobal1", "liquidity")): slots[base + i] = (n, pid)
        ts = p["tickSpacing"]
        for t in sorted(p["ticks"]):
            s = mapslot(w(t), base + 4)
            for i, n in enumerate(("tick.liq", "tick.fgo0", "tick.fgo1")): slots[s + i] = (n, pid, t)
            comp = t // ts  # ticks used in positions are multiples of the spacing (TickBitmap.flipTick requires it)
            assert t % ts == 0
            slots[mapslot(w(comp >> 8), base + 5)] = ("bitmap", pid, comp >> 8)
        curs |= {p["c0"], p["c1"]}
    for c in curs: slots[mapslot(w(c), 1)] = ("protocolFeesAccrued", c)
    for (pid, owner, tl, tu, salt) in positions:
        key = keccak(owner.to_bytes(20, "big") + (tl % (1 << 24)).to_bytes(3, "big") + (tu % (1 << 24)).to_bytes(3, "big") + w(salt))
        s = mapslot(key, pools[pid]["base"] + 6)
        for i, n in enumerate(("pos.liq", "pos.fgi0", "pos.fgi1")): slots[s + i] = (n, pid, owner, tl, tu, salt)
    for (holder, cid) in claims: slots[mapslot(w(cid), mapslot(w(holder), 4))] = ("claim", holder, cid)
    return slots, {"pools": pools, "positions": positions, "claims": claims, "unknownLogs": unknown, "currencies": curs}
if __name__ == "__main__":
    d = json.load(open("out/pm_logs.json"))
    slots, m = build(d["logs"])
    from collections import Counter
    print(len(slots), Counter(v[0] for v in slots.values()))
    print("pools", len(m["pools"]), "positions", len(m["positions"]), "claims", len(m["claims"]), "unknown logs", m["unknownLogs"], "currencies", len(m["currencies"]))
    print("positions with nonzero net liquidity by events:", sum(1 for v in m["positions"].values() if v), "negative:", sum(1 for v in m["positions"].values() if v < 0))
    print("claims nonzero by events:", sum(1 for (h, c), v in m["claims"].items() if v and h), "negative non-zero-address:", sum(1 for (h, c), v in m["claims"].items() if v < 0 and h))
