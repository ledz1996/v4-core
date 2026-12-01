#!/usr/bin/env python3
"""cycle 047 / lifecycle-probe, Part B extension: the rollback sequences with the network's own native-asset
token contract as the ERC-20 currency (Celo: CELO at 0x471E...a438, Polygon: POL at 0x...1010). The token code is
the chain's own (not overridden); PoolManager and driver are this checkout's code at the scratch addresses.
Read-only: web3_clientVersion, eth_blockNumber, eth_call with state override.
Usage: python3 -I partb_dual.py <codes.json> <driver artifact json> <rpc> <out.json> <label>"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import partb as P
from partb import *

def program():
    u = MARKI(1)
    u += ACT(SYNC_T) + MARKI(2)
    u += SUB(ACT(PAY, 7) + ACT(SETTLE, 0) + MARKI(1005)) + MARKI(3)
    u += SUB(ACT(PAY, 7) + ACT(SETTLE, 0), 1, 60_000) + MARKI(4)
    u += SUB(ACT(PAY, 7) + ACT(SETTLE, 0), 1, 200_000) + MARKI(5)
    u += ACT(SETTLE, 1) + MARKI(6)            # native value while the native-asset token is synced
    u += ACT(PAY, 7) + ACT(SETTLE, 0) + MARKI(7)
    u += ACT(TAKE_T, 7) + MARKI(8)
    u += SUB(ACT(TAKE_T, 10) + MARKI(1002)) + MARKI(9)
    u += SUB(ACT(TAKE_N, 10, 0) + MARKI(1003)) + MARKI(10)
    u += SUB(ACT(SYNC_N) + ACT(SETTLE, 10) + MARKI(1000)) + MARKI(11)
    # one payment, two interfaces: settle 9 as native, then sync the token and settle again without paying
    u += ACT(SYNC_N) + ACT(SETTLE, 9) + MARKI(20)
    u += ACT(SYNC_T) + ACT(SETTLE, 0) + MARKI(21)
    u += ACT(SQ_N) + MARKI(22)
    # sync the token first, then try to be credited twice for value that arrives natively
    u += ACT(SYNC_T) + ACT(TAKE_N, 5, 0) + MARKI(12)
    u += ACT(SETTLE, 0) + MARKI(23)           # balance fell below the synced reserves
    u += ACT(SYNC_T) + ACT(PAY, 5) + ACT(SETTLE, 0) + MARKI(13)
    u += ACT(SQ_N) + ACT(SQ_T) + MARKI(14)
    return MARKI(0) + UNLOCK(u) + MARKI(15)

def main():
    c = json.load(open(sys.argv[1]))
    art = json.load(open(sys.argv[2]))
    url, out, label = sys.argv[3], sys.argv[4], sys.argv[5]
    p = program()
    pad = (32 - len(p) % 32) % 32
    data = c["runAll"] + P._u(32, 32).hex() + P._u(32, len(p)).hex() + (p + b"\x00" * pad).hex()
    ov = {c["pm"]: {"code": c["pm_code"], "balance": hex(P.BAL)},
          c["drv"]: {"code": art["deployedBytecode"]["object"], "balance": hex(P.BAL)},
          P.CALLER: {"balance": hex(10 ** 20)}}
    res = {"label": label, "rpc": url, "clientVersion": P.rpc(url, "web3_clientVersion", [])}
    bn = P.rpc(url, "eth_blockNumber", [])
    res["blockNumber"] = bn
    r = P.rpc(url, "eth_call", [{"from": P.CALLER, "to": c["drv"], "data": data, "gas": hex(8_000_000)}, bn["result"], ov], timeout=120)
    res["eth_call_raw"] = r
    if not (isinstance(r.get("result"), str) and len(r["result"]) > 130):
        json.dump(res, open(out, "w"), indent=1)
        print(label, "NO DIGEST", r)
        return
    st, gw = P.decode(r["result"])
    res["state"], res["gaswords"] = st, gw
    json.dump(res, open(out, "w"), indent=1)
    lab = P.labels(st)
    marks, flags = {}, {}
    i = 0
    last = None
    while i < len(st):
        if lab[i].startswith("mark") and len(lab[i].split()) == 2:
            last = int(lab[i].split()[1])
            marks.setdefault(last, []).append(st[i + 1:i + 13])
            i += 13
        else:
            flags.setdefault(last, []).append(st[i])
            i += 1
    F = P.FIELDS
    def f(m, name, k=0):
        v = marks[m][k][F.index(name)]
        return v if v < 2 ** 255 else v - 2 ** 256
    print(label, "client", res["clientVersion"].get("result"), "block", bn["result"], "state words", len(st))
    for m in sorted(marks):
        for k in range(len(marks[m])):
            print("  mark %-5d lock=%d count=%d res=%d cur=%s dNative=%d dToken=%d pmNative=%d pmToken=%d drvNative=%d drvToken=%d  flags after: %s" % (
                m, f(m, F[0], k), f(m, F[1], k), f(m, F[2], k), hex(f(m, F[3], k))[:10], f(m, F[4], k), f(m, F[5], k),
                f(m, F[7], k) - P.BAL, f(m, F[8], k) - P.BAL, f(m, F[9], k) - P.BAL, f(m, F[10], k) - P.BAL, flags.get(m, []) if k == len(marks[m]) - 1 else ""))
    checks = []
    def chk(name, cond):
        checks.append((name, bool(cond)))
    chk("token interface shows the native balance at every mark (dual interface)",
        all(x[F.index("pm.nativeBalance")] == x[F.index("pm.tokenBalance")] and x[F.index("driver.nativeBalance")] == x[F.index("driver.tokenBalance")] for v in marks.values() for x in v))
    for a, b in ((3, 2), (4, 2), (5, 2), (9, 8), (10, 8), (11, 8)):
        chk("mark %d (after a failed subcall) equals mark %d" % (a, b), marks[a][0] == marks[b][0])
    chk("mark 6: settle with value while the token is synced is refused", flags[5][-2:] == [0, 0xB0EC849E] or flags.get(5, [])[-2:] == [0, 0xB0EC849E])
    chk("mark 21: second settle through the token interface credits nothing", f(21, "delta(driver,token)") == 0 and f(21, "delta(driver,native)") == 9)
    chk("mark 15: balances equal mark 0", marks[15][0][7:11] == marks[0][0][7:11])
    chk("mark 15: lock closed, count zero", marks[15][0][0] == 0 and marks[15][0][1] == 0)
    res["checks"] = checks
    json.dump(res, open(out, "w"), indent=1)
    for n, okk in checks:
        print("  [%s] %s" % ("ok" if okk else "DIFFERENT", n))

main()
