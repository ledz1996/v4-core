"""Build the set of PoolManager storage keys to ask proofs for at the Arc head, from logs of the newest blocks.
Slot derivations follow src/: _pools at slot 6 (src/PoolManager.sol:93 after Owned.owner 0, protocolFeesAccrued 1,
protocolFeeController 2, isOperator 3, balanceOf 4, allowance 5), Pool.State (src/libraries/Pool.sol:83-91),
TickInfo three words (Pool.sol:68-77), Position.State three words and its key (src/libraries/Position.sol:19-25, 47-62).
usage: watchset.py <blocks back> <out.json>"""
import json, os, sys, time
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from arcrpc import *
M = (1 << 256) - 1
def b32(x): return (x & M).to_bytes(32, "big")
def mslot(key32, slot): return int.from_bytes(keccak(key32 + b32(slot)), "big")
def sx(h, bits):
    v = int(h, 16) & ((1 << bits) - 1); return v - (1 << bits) if v >> (bits - 1) else v
T_SWAP = "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f"
T_ML = "0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec"
T_6909 = "0x1b3d7edb2e9c0b0e7c525b20aaaef0f5940d2ed71663c7d39266ecafac728859"
def main(back, outp):
    head = int(rpc(OFFICIAL, "eth_blockNumber", []), 16); logs = []
    for a in range(head - back, head + 1, 5000):
        logs += rpc(OFFICIAL, "eth_getLogs", [{"address": PM, "fromBlock": hex(a), "toBlock": hex(min(head, a + 4999))}], 60)
    pools = {}; keys = {0: "owner", 2: "protocolFeeController"}; perpool = {}
    for l in logs:
        t0 = l["topics"][0]
        if t0 in (T_SWAP, T_ML):
            pid = l["topics"][1]; p = pools.setdefault(pid, {"swaps": 0, "ml": 0, "ticks": set(), "pos": set()})
            d = l["data"][2:]
            if t0 == T_SWAP: p["swaps"] += 1
            else:
                p["ml"] += 1; owner = int(l["topics"][2], 16); tl = sx(d[0:64], 24); tu = sx(d[64:128], 24); salt = bytes.fromhex(d[192:256])
                p["ticks"] |= {tl, tu}; p["pos"].add((owner, tl, tu, salt))
        elif t0 == T_6909:
            frm, to, cid = (int(x, 16) for x in l["topics"][1:4])
            for o in (frm, to):
                if o: keys[mslot(b32(cid), mslot(b32(o), 4))] = "claim"
    # pool keys from the PositionManager, current tick and bitmap words
    order = sorted(pools, key=lambda k: -(pools[k]["swaps"] + 5 * pools[k]["ml"]))
    pk = batch(OFFICIAL, [("eth_call", [{"to": POSM, "data": "0x86b6be7d" + k[2:52].ljust(64, "0")}, hex(head)]) for k in order])
    info = {}
    for pid, r in zip(order, pk):
        base = mslot(bytes.fromhex(pid[2:]), 6); p = pools[pid]; raw = bytes.fromhex(r[2:])
        c0, c1, fee, sp, hooks = (int.from_bytes(raw[i * 32:(i + 1) * 32], "big") for i in range(5))
        info[pid] = {"base": base, "currency0": c0, "currency1": c1, "fee": fee, "spacing": sp, "hooks": hooks, "swaps": p["swaps"], "ml": p["ml"]}
        for i, nm in enumerate(("slot0", "feeGrowthGlobal0", "feeGrowthGlobal1", "liquidity")): keys[(base + i) & M] = nm
        if c0 or c1 or sp:
            for c in (c0, c1): keys[mslot(b32(c), 1)] = "protocolFeesAccrued"
    s0 = batch(OFFICIAL, [("eth_getStorageAt", [PM, hex(info[k]["base"]), hex(head)]) for k in order])
    bm = []
    for pid, w in zip(order, s0):
        tick = sx(hex((int(w, 16) >> 160) & 0xffffff), 24); i = info[pid]; i["tick"] = tick; sp = i["spacing"]
        if not sp:
            ts = sorted(pools[pid]["ticks"]);
            import math
            g = 0
            for t in ts: g = math.gcd(g, abs(t))
            i["spacingGuess"] = g; sp = g if 0 < g < 32768 else 0
        i["words"] = []
        if sp:
            c = tick // sp
            span = 3 if sp <= 2 else 2
            for wd in range((c >> 8) - span, (c >> 8) + span + 1):
                slot = mslot(b32(wd), i["base"] + 5); keys[slot] = "bitmap"; bm.append((pid, wd, slot)); i["words"].append(wd)
    vals = batch(OFFICIAL, [("eth_getStorageAt", [PM, hex(s), hex(head)]) for _, _, s in bm])
    for (pid, wd, slot), v in zip(bm, vals):
        v = int(v, 16); i = info[pid]; sp = i["spacing"] or i.get("spacingGuess")
        for bit in range(256):
            if v >> bit & 1: pools[pid]["ticks"].add(((wd << 8) + bit) * sp)
    for pid in order:
        i = info[pid]; tk = sorted(pools[pid]["ticks"], key=lambda t: abs(t - i["tick"]))[:60]
        for t in tk:
            s = mslot(b32(t), i["base"] + 4)
            for j in range(3): keys[(s + j) & M] = "tick"
        for (owner, tl, tu, salt) in pools[pid]["pos"]:
            pkey = keccak(owner.to_bytes(20, "big") + (tl & 0xffffff).to_bytes(3, "big") + (tu & 0xffffff).to_bytes(3, "big") + salt)
            s = mslot(pkey, i["base"] + 6)
            for j in range(3): keys[(s + j) & M] = "position"
        i["ticksWatched"] = len(tk); i["positionsWatched"] = len(pools[pid]["pos"])
    # priority order: global words; then tier 1 for every pool (state words, protocol fee words, bitmap word at the tick and its
    # neighbours, four nearest ticks); then tier 2 by activity (more bitmap words, ticks nearest first, positions)
    order_keys = [k for k, v in keys.items() if v in ("owner", "protocolFeeController", "claim")]; seen = set(order_keys)
    def add(ks):
        for k in ks:
            if k not in seen: seen.add(k); order_keys.append(k)
    def parts(pid):
        i = info[pid]; b = i["base"]; sp = i["spacing"] or i.get("spacingGuess") or 0
        cw = ((i["tick"] // sp) >> 8) if sp else 0
        words = sorted(i["words"], key=lambda w: abs(w - cw))
        ticks = sorted(pools[pid]["ticks"], key=lambda t: abs(t - i["tick"]))[:60]
        st = [(b + j) & M for j in range(4)] + [mslot(b32(c), 1) for c in (i["currency0"], i["currency1"]) if (i["currency0"] or i["currency1"] or i["spacing"])]
        tk = lambda t: [(mslot(b32(t), b + 4) + j) & M for j in range(3)]
        pos = []
        for (owner, tl, tu, salt) in pools[pid]["pos"]:
            pkey = keccak(owner.to_bytes(20, "big") + (tl & 0xffffff).to_bytes(3, "big") + (tu & 0xffffff).to_bytes(3, "big") + salt)
            pos += [(mslot(pkey, b + 6) + j) & M for j in range(3)]
        return st, [mslot(b32(w), b + 5) for w in words], [tk(t) for t in ticks], pos
    P = {pid: parts(pid) for pid in order}
    if os.environ.get("ML_FIRST"):
        # tier 0 (third capture): pools whose liquidity changed at least three times in the window get every watched word first
        for pid in sorted(order, key=lambda k: -pools[k]["ml"]):
            if pools[pid]["ml"] >= 3:
                st, wd, tks, pos = P[pid]; add(st); add(wd); add(pos)
                for t in tks[:40]: add(t)
    for pid in order:
        st, wd, tks, pos = P[pid]; add(st); add(wd[:3])
        for t in tks[:4]: add(t)
    for pid in order:
        st, wd, tks, pos = P[pid]; add(wd)
        for t in tks[:16]: add(t)
        add(pos)
    for pid in order:
        for t in P[pid][2]: add(t)
    out = {"order": ["0x%064x" % k for k in order_keys], "head": head, "back": back, "builtAt": time.time(), "logs": len(logs), "pools": {k: {**v, "base": hex(v["base"]), "currency0": hex(v["currency0"]), "currency1": hex(v["currency1"]), "hooks": hex(v["hooks"])} for k, v in info.items()},
           "keys": {"0x%064x" % k: v for k, v in keys.items()}}
    json.dump(out, open(outp, "w"))
    from collections import Counter
    print("head", head, "logs", len(logs), "pools", len(info), "keys", len(keys), Counter(keys.values()))
if __name__ == "__main__": main(int(sys.argv[1]), sys.argv[2])
