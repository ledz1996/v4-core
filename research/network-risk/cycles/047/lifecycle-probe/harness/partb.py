#!/usr/bin/env python3
"""cycle 047 / lifecycle-probe, Part B (rebuilt).

  python3 -I partb.py deploy  <anvil_rpc> <forge out dir with the PoolManager> <forge out dir with Driver.sol>
                              <PoolManager artifact name> <codes.json>
  python3 -I partb.py run     <codes.json> <rpc> <out.json> [label] [--broken <codes_broken.json>] [--gas N]
  python3 -I partb.py nets    <codes.json> <networks.json> <raw_dir> [name,name,...] [--gas N]
  python3 -I partb.py compare <ref.json> <raw_dir> [--perturb] [--json <file>]
  python3 -I partb.py show    <result.json>

Only these methods are sent to a network endpoint: web3_clientVersion, eth_chainId, eth_blockNumber,
eth_call (with a state override). Nothing is ever signed for or sent to a network; the scratch key below is
used on local anvil only.
"""
import json, sys, os, time, subprocess, urllib.request, urllib.error

KEY = "0x" + "4c" * 31 + "47"  # scratch deployer key, local anvil only
CALLER = "0x00000000000000000000000000000000000c0047"
GAS = 16_000_000


# ---------------------------------------------------------------- script assembler (see harness/Driver.sol)
def _u(n, v):
    return v.to_bytes(n, "big")


def MARKI(t): return b"\x01" + _u(2, t)
def ACT(k, x=0, y=0): return b"\x02" + bytes([k]) + _u(4, x) + bytes([y])
def SUB(prog, mode=0, gas=0): return b"\x03" + _u(4, gas) + bytes([mode]) + _u(2, len(prog)) + prog
def UNLOCK(prog, gas=0): return b"\x04" + _u(4, gas) + _u(2, len(prog)) + prog
def NEST(gas, rev, oog): return b"\x05" + _u(4, gas) + bytes([rev, oog])
def GASIN(t): return b"\x06" + _u(2, t)
def BURN(t): return b"\x07" + _u(2, t)
def FRAME(t, gas): return b"\x08" + _u(2, t) + _u(4, gas)
TINY = b"\x09"
def TAKEBURN(t): return b"\x0a" + _u(2, t)
POKE = b"\x0b"
def STATIC(prog): return b"\x0c" + _u(2, len(prog)) + prog


SYNC_N, SYNC_T, SETTLE, SETTLEFOR, TAKE_N, TAKE_T, MINT, BURNC, CLEAR, PAY, UNLOCK_A, SQ_N, SQ_T = range(1, 14)
ST = 0x80
OOG_NATIVE = [3_000, 8_000, 15_000, 22_000, 30_000, 45_000, 60_000, 200_000]
OOG_TOKEN = [20_000, 60_000, 120_000]
NESTS = [(0x0, 0x0), (0x8, 0x0), (0x4, 0x8), (0xA, 0x0), (0x2, 0x4), (0xF, 0x2)]


def program():
    # sequence 1: native
    s1 = MARKI(1)
    # A: a settle with value succeeds inside a subcall that then reverts
    s1 += SUB(ACT(SYNC_N) + ACT(SETTLE, 10) + MARKI(1000)) + POKE + MARKI(2)
    # B: the same, the subcall runs out of gas at several allowances
    for i, al in enumerate(OOG_NATIVE):
        s1 += SUB(ACT(SYNC_N) + ACT(SETTLE, 10), 1, al) + MARKI(10 + i)
    # B2: the PoolManager itself runs out of gas inside settle (ok flags are gas-dependent: gas list)
    s1 += SUB(ACT(SYNC_N) + TINY) + MARKI(19)
    # C: a take whose native payout reverts inside the PoolManager after the delta write
    s1 += ACT(TAKE_N, 10, 1) + MARKI(20)
    # C': a take succeeds inside a subcall that then reverts
    s1 += SUB(ACT(TAKE_N, 10, 0) + MARKI(1002)) + MARKI(21)
    # C'': the payee burns everything the PoolManager forwards (subcall capped at 1,200,000)
    s1 += SUB(TAKEBURN(1003) + MARKI(1003), 0, 1_200_000) + MARKI(22)
    # F: four nested frames, each reverting or burning independently
    for i, (rev, oog) in enumerate(NESTS):
        s1 += NEST(600_000, rev, oog) + MARKI(50 + i) + ACT(SQ_N) + MARKI(60 + i)
    # settleFor another account inside a reverted frame
    s1 += SUB(ACT(SYNC_N) + ACT(SETTLEFOR, 4) + MARKI(1004)) + MARKI(70)
    s1 += ACT(SQ_N) + MARKI(80)

    # sequence 2: token and claims
    s2 = MARKI(101)
    s2 += ACT(TAKE_T, 0xDEAD) + MARKI(110)  # the token transfer reverts after the delta write
    s2 += SUB(ACT(TAKE_T, 10) + MARKI(1002)) + MARKI(111)
    # D: sync, reverted settle, out-of-gas settles, real settle
    s2 += ACT(SYNC_T) + MARKI(120)
    s2 += SUB(ACT(PAY, 7) + ACT(SETTLE, 0) + MARKI(1005)) + MARKI(121)
    for i, al in enumerate(OOG_TOKEN):
        s2 += SUB(ACT(PAY, 7) + ACT(SETTLE, 0), 1, al) + MARKI(122 + i)
    s2 += ACT(PAY, 7) + ACT(SETTLE, 0) + MARKI(126)
    s2 += ACT(TAKE_T, 7) + MARKI(127)
    # E: mint, reverted burn, reverted mint, real burn
    s2 += ACT(MINT, 10) + MARKI(130)
    s2 += SUB(ACT(BURNC, 10) + MARKI(1006)) + MARKI(131)
    s2 += SUB(ACT(MINT, 5) + MARKI(1007)) + MARKI(132)
    s2 += ACT(BURNC, 10) + MARKI(133)
    s2 += SUB(ACT(SYNC_N) + ACT(SETTLE, 3) + ACT(CLEAR, 3) + MARKI(1008)) + MARKI(134)
    # state-changing PoolManager calls inside STATICCALL
    # (each violation is an exceptional halt that burns the gas it was given: 50,000 direct, 600,000 per frame)
    s2 += ACT(SYNC_T | ST) + ACT(TAKE_T | ST, 1) + ACT(MINT | ST, 1) + STATIC(ACT(SYNC_T)) + STATIC(ACT(MINT, 1)) + MARKI(140)
    # a nested unlock is refused
    s2 += ACT(UNLOCK_A) + MARKI(141)
    # a token sync is left pending on purpose
    s2 += ACT(SYNC_T) + MARKI(180)

    # sequence 3: the next unlock of the same call
    s3 = MARKI(201)
    s3 += ACT(SETTLE, 0) + MARKI(202)  # against the stale sync: nothing was paid
    s3 += ACT(SYNC_T) + ACT(SETTLE, 1) + MARKI(203)  # native value with a token synced: refused
    s3 += ACT(SYNC_N) + ACT(SETTLE, 1) + MARKI(204)
    s3 += ACT(SQ_N) + ACT(SQ_T) + MARKI(280)

    # sequence 4: a subcall burns all it is given, then the PoolManager steps that follow
    s4 = GASIN(401) + BURN(402) + ACT(SYNC_N) + ACT(SETTLE, 3) + ACT(TAKE_N, 3, 0) + MARKI(403)

    p = MARKI(0)
    p += UNLOCK(s1) + MARKI(100)
    p += UNLOCK(s2) + MARKI(200)  # between two unlocks of one call
    p += UNLOCK(s3) + MARKI(300)
    # outside any unlock
    p += ACT(TAKE_N, 1) + ACT(SETTLE, 0) + ACT(MINT, 1) + ACT(SYNC_T) + MARKI(301)
    p += ACT(SYNC_N) + MARKI(302)
    p += GASIN(310) + FRAME(311, 1_000_000)
    p += UNLOCK(s4, 7_000_000) + MARKI(400)
    return p


def calldata(c):
    p = program()
    pad = (32 - len(p) % 32) % 32
    return c["runAll"] + _u(32, 32).hex() + _u(32, len(p)).hex() + (p + b"\x00" * pad).hex()
MARK = 0xF0000000
PROBE = 0xE0000000
FIELDS = ["lock", "nonzeroDeltaCount", "syncedReserves", "syncedCurrency", "delta(driver,native)",
          "delta(driver,token)", "delta(tokenContract,native)", "pm.nativeBalance", "pm.tokenBalance",
          "driver.nativeBalance", "driver.tokenBalance", "driver.claims(token)"]
BAL = 10 ** 21


def rpc(url, method, params, timeout=60):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/json", "User-Agent": "rpc-probe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": {"code": e.code, "message": "HTTP %d %s" % (e.code, e.read()[:300].decode(errors="replace"))}}
    except Exception as e:  # noqa
        return {"error": {"code": -1, "message": repr(e)[:300]}}


def sh(*a):
    return subprocess.check_output(a, text=True).strip()


def deploy(anvil, outdir, drvdir, pmname, out):
    dep = sh("cast", "wallet", "address", "--private-key", KEY)
    rpc(anvil, "anvil_setBalance", [dep, hex(10 ** 24)])

    def art(path, name, d=None):
        return json.load(open(os.path.join(d or outdir, path, name + ".json")))["bytecode"]["object"]

    def create(code):
        return json.loads(sh("cast", "send", "--rpc-url", anvil, "--private-key", KEY, "--create", code, "--json"))["contractAddress"]

    nonce = int(rpc(anvil, "eth_getTransactionCount", [dep, "latest"])["result"], 16)
    assert nonce == 0, "deployer nonce must be 0 so that the scratch addresses are the fixed ones"
    pm = create(art(pmname + ".sol", pmname) + dep[2:].lower().rjust(64, "0"))
    tok = create(art("Driver.sol", "MiniToken", drvdir))
    drv = create(art("Driver.sol", "Driver", drvdir))
    c = {"deployer": dep, "pm": pm.lower(), "tok": tok.lower(), "drv": drv.lower(), "pm_artifact": pmname}
    for k in ("pm", "tok", "drv"):
        c[k + "_code"] = rpc(anvil, "eth_getCode", [c[k], "latest"])["result"]
    c["pm_slot0"] = rpc(anvil, "eth_getStorageAt", [pm, "0x0", "latest"])["result"]
    c["runAll"] = sh("cast", "sig", "runAll(bytes)")
    # the driver must point at these addresses (compiled in as constants)
    assert sh("cast", "call", "--rpc-url", anvil, drv, "pm()(address)").lower() == c["pm"], "driver constant pm"
    assert sh("cast", "call", "--rpc-url", anvil, drv, "tok()(address)").lower() == c["tok"], "driver constant tok"
    # the NoDelegateCall immutable embeds the PoolManager's own address
    c["pm_self_occurrences"] = c["pm_code"].lower().count(c["pm"][2:])
    json.dump(c, open(out, "w"), indent=1)
    print(json.dumps({k: (v if not k.endswith("_code") else "%d bytes" % ((len(v) - 2) // 2)) for k, v in c.items()}, indent=1))


def override(c, broken=None):
    o = {
        c["pm"]: {"code": c["pm_code"], "balance": hex(BAL), "stateDiff": {"0x" + "0" * 64: c["pm_slot0"]}},
        c["tok"]: {"code": c["tok_code"]},
        c["drv"]: {"code": c["drv_code"], "balance": hex(BAL)},
        CALLER: {"balance": hex(10 ** 20)},
    }
    if broken:
        o[c["pm"]]["code"] = broken["pm_code"]
        o[c["drv"]]["stateDiff"] = {"0x" + "0" * 64: "0x" + "0" * 63 + "1"}
    return o


def decode(ret):
    b = bytes.fromhex(ret[2:])
    w = [int.from_bytes(b[i:i + 32], "big") for i in range(0, len(b), 32)]
    o1, o2 = w[0] // 32, w[1] // 32
    s = w[o1 + 1:o1 + 1 + w[o1]]
    g = w[o2 + 1:o2 + 1 + w[o2]]
    return s, g


def run(c, url, label="", broken=None, gas=GAS, network=True):
    res = {"label": label, "rpc": url, "gas": gas}
    res["clientVersion"] = rpc(url, "web3_clientVersion", [])
    res["chainId"] = rpc(url, "eth_chainId", [])
    bn = rpc(url, "eth_blockNumber", [])
    res["blockNumber"] = bn
    blk = bn.get("result", "latest")
    call = {"from": CALLER, "to": c["drv"], "data": calldata(c), "gas": hex(gas)}
    r = rpc(url, "eth_call", [call, blk, override(c, broken)], timeout=120)
    res["eth_call_raw"] = r
    res["override_accepted"] = False
    if isinstance(r.get("result"), str) and len(r["result"]) > 2 + 128:
        try:
            res["state"], res["gaswords"] = decode(r["result"])
            res["override_accepted"] = True
        except Exception as e:  # noqa
            res["decode_error"] = repr(e)
    return res


def labels(st):
    """a label for every word of the state list: (mark tag, field) or a flag after a mark"""
    out = []
    i = 0
    last = None
    k = 0
    while i < len(st):
        if MARK <= st[i] < MARK + 100000 and i + 12 < len(st) + 1:
            last = st[i] - MARK
            out.append("mark %d" % last)
            for f in FIELDS:
                out.append("mark %d %s" % (last, f))
            i += 13
            k = 0
        else:
            out.append("flag %d after mark %s" % (k, last))
            k += 1
            i += 1
    return out[:len(st)]


def compare_state(ref, got):
    diffs = []
    lab = labels(ref)
    if len(ref) != len(got):
        diffs.append({"what": "length", "ref": len(ref), "got": len(got)})
    for i, (u, v) in enumerate(zip(ref, got)):
        if u != v:
            diffs.append({"index": i, "where": lab[i], "ref": u, "got": v})
    return diffs


def parse_gas(gs):
    marks, probes, tiny = {}, {}, None
    gs = list(gs)
    i = 0
    while i < len(gs):
        t = gs[i]
        if PROBE <= t < MARK:
            tag = t - PROBE
            if tag == 1001:
                tiny = gs[i + 1:i + 6]
                i += 6
            else:
                probes.setdefault(tag, []).append((gs[i + 1], gs[i + 2]))
                i += 3
        else:
            marks.setdefault(t - MARK, []).append(gs[i + 1])
            i += 2
    return marks, probes, tiny


def rule(probes):
    """forwarding rule implied by the probes.
    310/401: (gas before the CALL, gasleft() at callee entry). 311/402/1003: (before, after a callee that burned all)."""
    out = {}
    for tag, lst in sorted(probes.items()):
        g0, g1 = lst[0]
        if tag in (310, 401):
            kept = g0 - g1
            out[tag] = {"before": g0, "callee_entry": g1, "not_forwarded": kept, "not_forwarded_fraction": round(kept / g0, 6)}
        else:
            out[tag] = {"before": g0, "after_burn": g1, "left_fraction": round(g1 / g0, 6)}
    fr = [v["left_fraction"] for k, v in out.items() if k in (311, 402)]
    if fr:
        f = sum(fr) / len(fr)
        out["implied_rule"] = "63/64" if abs(f - 1 / 64) < 0.002 else ("98/100" if abs(f - 0.02) < 0.002 else "other (%.5f left)" % f)
    return out


def main():
    a = [x for x in sys.argv[1:]]
    gas = GAS
    if "--gas" in a:
        i = a.index("--gas")
        gas = int(a[i + 1])
        del a[i:i + 2]
    cmd = a[0]
    if cmd == "deploy":
        deploy(a[1], a[2], a[3], a[4], a[5])
    elif cmd == "run":
        c = json.load(open(a[1]))
        broken = None
        if "--broken" in a:
            i = a.index("--broken")
            broken = json.load(open(a[i + 1]))
            del a[i:i + 2]
        r = run(c, a[2], a[4] if len(a) > 4 else "", broken, gas)
        json.dump(r, open(a[3], "w"), indent=1)
        print(a[3], "accepted=", r.get("override_accepted"), "state words=", len(r.get("state", [])),
              "gas words=", len(r.get("gaswords", [])), "" if r.get("override_accepted") else r["eth_call_raw"])
    elif cmd == "nets":
        c = json.load(open(a[1]))
        nets = json.load(open(a[2]))["networks"]
        od = a[3]
        os.makedirs(od, exist_ok=True)
        only = a[4].split(",") if len(a) > 4 else None
        for n in nets:
            if only and n["name"] not in only:
                continue
            r = run(c, n["rpc"], n["name"], None, gas)
            json.dump(r, open(os.path.join(od, "%d.json" % n["chainId"]), "w"), indent=1)
            cv = r["clientVersion"].get("result", r["clientVersion"].get("error"))
            err = r["eth_call_raw"].get("error")
            print("%-16s %-8s accepted=%s client=%s err=%s" % (n["name"], n["chainId"], r.get("override_accepted"),
                                                              str(cv)[:70], str(err)[:200] if err else ""), flush=True)
            time.sleep(1)
    elif cmd == "compare":
        ref = json.load(open(a[1]))
        od = a[2]
        rst = list(ref["state"])
        note = None
        if "--perturb" in a:
            # negative control: hand-edit one expected field (mark 2, delta(driver,native)) in the reference
            i = rst.index(MARK + 2)
            rst[i + 5] += 1
            note = "reference perturbed by hand at index %d (%s): %d -> %d" % (i + 5, labels(rst)[i + 5], rst[i + 5] - 1, rst[i + 5])
        rmarks, rprobes, rtiny = parse_gas(ref["gaswords"])
        report = {"_note": note, "_reference": {"gas": ref.get("gas"), "state_words": len(rst), "tiny_settle_ok": rtiny, "probes": rule(rprobes)}}
        for fn in sorted(os.listdir(od), key=lambda x: int(x.split(".")[0]) if x.split(".")[0].isdigit() else 0):
            if not fn.endswith(".json"):
                continue
            r = json.load(open(os.path.join(od, fn)))
            name = r["label"] or fn
            cv = r["clientVersion"].get("result", r["clientVersion"].get("error"))
            if "state" not in r:
                report[name] = {"status": "NO DIGEST", "client": cv, "error": r["eth_call_raw"].get("error", r["eth_call_raw"])}
                continue
            diffs = compare_state(rst, r["state"])
            marks, probes, tiny = parse_gas(r["gaswords"])
            gd = {}
            for t in rmarks:
                if marks.get(t) != rmarks[t]:
                    gd[t] = [x - y for x, y in zip(marks.get(t, []), rmarks[t])]
            report[name] = {"status": "STATE DIFF" if diffs else "state identical", "client": cv,
                            "block": r["blockNumber"].get("result"), "gas": r.get("gas"),
                            "n_state_diffs": len(diffs), "state_diffs": diffs[:30],
                            "gas_marks_identical": not gd, "n_gas_marks_differing": len(gd),
                            "gas_marks_minus_ref_sample": dict(list(sorted(gd.items()))[:6]),
                            "tiny_settle_ok": tiny, "probes": rule(probes)}
        if "--json" in a:
            json.dump(report, open(a[a.index("--json") + 1], "w"), indent=1)
        for k, v in report.items():
            if k.startswith("_"):
                print(k, json.dumps(v))
                continue
            print("%-16s %-16s diffs=%-3s gasMarksSame=%-5s tiny=%s rule=%s client=%s" % (
                k, v["status"], v.get("n_state_diffs", "-"), v.get("gas_marks_identical", "-"), v.get("tiny_settle_ok"),
                (v.get("probes") or {}).get("implied_rule"), str(v.get("client"))[:60]))
            for d in v.get("state_diffs", [])[:8]:
                print("      ", d)
            if v["status"] == "NO DIGEST":
                print("      ", str(v["error"])[:300])
    elif cmd == "show":
        r = json.load(open(a[1]))
        st = r["state"]
        lab = labels(st)
        for i, (l, v) in enumerate(zip(lab, st)):
            if l.startswith("mark") and len(l.split()) == 2:
                print()
                print(l, end=": ")
            elif l.startswith("flag"):
                print("\n   %s = %d" % (l, v), end="")
            else:
                sv = v if v < 2 ** 255 else v - 2 ** 256
                print("%s=%s" % (l.split(" ", 2)[2].split("(")[0][:14] + ("(" + l.split("(")[1] if "(" in l else ""), sv), end="  ")
        print()
        m, p, t = parse_gas(r["gaswords"])
        print("gas marks:", m)
        print("probes:", rule(p))
        print("tiny settle ok flags (gas 0,300,700,1500,5000 plus stipend):", t)


if __name__ == "__main__":
    main()
