#!/usr/bin/env python3
"""cycle 049 / tempo-tip20-inflow-payout live differential.
python3 -I run.py <harness_dir> <dump.log> <out.json> [--face] [--perturb]
Read-only: eth_getStorageAt, eth_call with state override, eth_getBlockByNumber on rpc.mainnet.tempo.xyz."""
import sys, json, subprocess
sys.path.insert(0, sys.argv[1])
from rpc import rpc

PM = "0x00000000000000000000000000000000c0049001"
D = "0x00000000000000000000000000000000c0049d01"
R1 = "0x00000000000000000000000000000000c0049e01"
R2 = "0x00000000000000000000000000000000c0049e02"
FACE = "0x00000000000000000000000000000000c0049f01"
FROM = "0x00000000000000000000000000000000c0049a01"
PATHUSD = "0x20c0000000000000000000000000000000000000"
GUARD = "0xb10c000000000000000000000000000000000000"
A = 1_000_000  # 1 pathUSD (6 decimals)

def codes(log):
    lines = open(log).read().split("\n")
    c = {}
    for i, l in enumerate(lines):
        for k in ("PMCODE", "DRVCODE", "EXECCODE", "FACECODE"):
            if l.strip() == k:
                c[k] = lines[i + 1].strip()
    return c

def slot(addr, idx):
    return subprocess.check_output(["cast", "index", "address", addr, str(idx)], text=True).strip()

def h32(v): return "0x" + format(v, "064x")

REG = "0xfdc0000000000000000000000000000000000000"
V1 = "0xc0049abc" + "fd" * 10 + "000000000001"   # virtual, master R1 (simulated registration by override)
V2 = "0xc0049abd" + "fd" * 10 + "000000000002"   # virtual, master PM (simulated registration by override)

def regslot(mid):
    return subprocess.check_output(["cast", "keccak", "0x" + "0" * 56 + mid + "0" * 64], text=True).strip()

def call(c, tok, s, a, nonce_hint, block):
    r2 = V1 if s == 11 else (V2 if s == 12 else R2)
    data = subprocess.check_output(["cast", "calldata", "run(address,address,address,address,uint256,uint256,uint256)",
                                    PM, tok, R1, r2, str(s), str(a), str(nonce_hint)], text=True).strip()
    ov = {PM: {"code": c["PMCODE"]}, D: {"code": c["DRVCODE"]}, R1: {"code": c["EXECCODE"]}, R2: {"code": c["EXECCODE"]}}
    if s in (11, 12):
        ov[REG] = {"stateDiff": {regslot("c0049abc"): "0x" + "0" * 24 + R1[2:], regslot("c0049abd"): "0x" + "0" * 24 + PM[2:]}}
    big = 10 ** 15
    if tok == PATHUSD:
        ov[PATHUSD] = {"stateDiff": {slot(D, 9): h32(big)}}
    else:
        # FaceToken: base mapping at slot 0; D and PM hold base units
        ov[FACE] = {"code": c["FACECODE"], "stateDiff": {slot(D, 0): h32(big), slot(PM, 0): h32(10 ** 30)}}
    r = rpc("eth_call", [{"from": FROM, "to": D, "data": data, "gas": hex(30_000_000)}, block, ov])
    if "result" not in r:
        return {"error": r.get("error")}
    out = subprocess.check_output(["cast", "abi-decode", "f()(uint256[])", r["result"]], text=True).strip()
    vals = [int(x.split(" ")[0]) for x in out.strip("[]").split(", ")] if out != "[]" else []
    return {"vals": vals}

def check(s, v, a, perturb=False):
    """Returns list of violations. Expected values from the invariant: credit == attacker outflow == a,
    PoolManager drop == debit."""
    bad = []
    exp_a = a + (1 if perturb else 0)
    if s in (1, 2, 3):
        d0, p0, d1, p1, paid, d2, p2, delta = v
        if paid != exp_a: bad.append(f"credit {paid} != attacker outflow argument {exp_a}")
        if paid != d0 - d1: bad.append(f"credit {paid} != attacker balance drop {d0-d1}")
        if p1 - p0 != paid: bad.append(f"PM rise {p1-p0} != credit {paid}")
        if p1 - p2 != paid: bad.append(f"PM drop on take {p1-p2} != debit {paid}")
        if d2 - d1 != paid: bad.append(f"recipient rise {d2-d1} != take amount {paid}")
        if delta != 0: bad.append(f"delta {delta}")
    elif s == 4:
        paid, pb, pa, paid2, delta = v
        if paid != exp_a: bad.append(f"credit {paid} != {exp_a}")
        if pb != pa: bad.append(f"PM balance changed on self-take {pb}->{pa}")
        if paid2 != 0: bad.append(f"re-credit after self-take {paid2}")
    elif s in (5, 6, 10):
        paid, p0, r0, g0, p1, r1, g1, delta = v[:8]
        if paid != exp_a: bad.append(f"credit {paid} != {exp_a}")
        if p0 - p1 != paid: bad.append(f"PM drop {p0-p1} != debit {paid}")
        moved = (r1 - r0) + (g1 - g0)
        if moved != paid: bad.append(f"recipient+guard rise {moved} != {paid}")
    elif s == 7:
        found, d0, p0, g0, ok, d1, p1, g1, paid, ok2, ok3, d2, p2, fnonce, fts, bts = v
        if found != exp_a: bad.append(f"guard receipt {found} != {exp_a}")
        if paid != p1 - p0: bad.append(f"credit {paid} != PM rise {p1-p0}")
        if paid > exp_a: bad.append(f"credit {paid} above attacker outflow {exp_a}")
        if ok2 or ok3: bad.append("receipt reclaimed after credit")
        if d2 - (d0 + found) > 0: bad.append("attacker net positive")
    elif s == 8:
        d0, p0, flags, d1, p1, paid = v
        if paid != 0: bad.append(f"credit {paid} from reward path")
        if p1 != p0: bad.append(f"PM balance moved {p0}->{p1}")
        if d1 > d0: bad.append("attacker balance rose")
    elif s == 11:
        paid, p0, m0, v0, p1, m1, v1, delta = v
        if paid != exp_a: bad.append(f"credit {paid} != {exp_a}")
        if p0 - p1 != paid: bad.append(f"PM drop {p0-p1} != debit {paid}")
        if m1 - m0 != paid: bad.append(f"master rise {m1-m0} != {paid}")
        if v1 != v0: bad.append("virtual address holds balance")
    elif s == 12:
        d0, p0, d1, p1, paid, d2, p2, delta = v
        if paid != exp_a or paid != d0 - d1: bad.append(f"credit {paid} vs outflow {d0-d1}")
        if p1 - p2 != paid: bad.append(f"PM drop {p1-p2} != debit {paid}")
    elif s == 9:
        (paid,) = v
        if paid != 0: bad.append(f"self-transfer credited {paid}")
    return bad

def main():
    hd, log, outp = sys.argv[1:4]
    face = "--face" in sys.argv
    perturb = "--perturb" in sys.argv
    global A
    if "--amount" in sys.argv:
        A = int(sys.argv[sys.argv.index("--amount") + 1])
    c = codes(log)
    blk = rpc("eth_getBlockByNumber", ["latest", False])["result"]
    block = blk["number"]
    nonce = int(rpc("eth_getStorageAt", [GUARD, "0x0", block])["result"], 16)
    res = {"block": int(block, 16), "timestamp": int(blk["timestamp"], 16), "guardNonceSlot0": nonce,
           "token": FACE if face else PATHUSD, "perturb": perturb, "amount": A, "cases": {}}
    scen = [1, 2, 3] if face else [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
    total_bad = 0
    for s in scen:
        r = call(c, FACE if face else PATHUSD, s, A, max(nonce, 1), block)
        if "vals" in r:
            r["violations"] = check(s, r["vals"], A, perturb and s == 1)
            total_bad += len(r["violations"])
        res["cases"][s] = r
        print(s, json.dumps(r))
    res["violationCount"] = total_bad
    json.dump(res, open(outp, "w"), indent=1)
    print("violations:", total_bad)

main()
