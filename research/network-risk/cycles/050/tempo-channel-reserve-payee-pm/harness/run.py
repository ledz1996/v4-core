#!/usr/bin/env python3
"""cycle 050 / tempo-channel-reserve-payee-pm live differential (read-only eth_call with state override).
python3 -I run.py <harness_dir> <dump.log> <out.json> [--amount A] [--face] [--stub] [--block N]
Attacker D (contract) = channel payer and operator; vouchers signed by a local key (authorizedSigner S).
Payee = this checkout's PoolManager at a scratch address. Token = real pathUSD precompile (or FaceToken)."""
import sys, json, subprocess
sys.path.insert(0, sys.argv[1])
from rpc import rpc

PM = "0x00000000000000000000000000000000c0050001"
D = "0x00000000000000000000000000000000c0050d01"
FACE = "0x00000000000000000000000000000000c0050f01"
STUB = "0x00000000000000000000000000000000c0050e01"
FROM = "0x00000000000000000000000000000000c0050a01"
PATHUSD = "0x20c0000000000000000000000000000000000000"
RES = "0x4d50500000000000000000000000000000000000"
CHAIN = 4217
KEY = "0x00000000000000000000000000000000000000000000000000000000c0de0050"   # local test key, attacker's own
BADKEY = "0x00000000000000000000000000000000000000000000000000000000c0de0051"
SALT = "0x" + "00" * 31 + "50"
H = subprocess.check_output(["cast", "keccak", "cycle050-expiring-nonce-hash"], text=True).strip()
DESC_T = "(address,address,address,address,bytes32,address,bytes32)"

def sh(*a): return subprocess.check_output(list(a), text=True).strip()
def h32(v): return "0x" + format(v, "064x")
def mslot(key_hex32, idx):  # keccak(key . slot)
    return sh("cast", "keccak", "0x" + key_hex32[2:].rjust(64, "0") + format(idx, "064x"))

S = sh("cast", "wallet", "address", "--private-key", KEY)
DESC = f"({D},{PM},{D},{{tok}},{SALT},{S},{H})"

def codes(log):
    lines = open(log).read().split("\n"); c = {}
    for i, l in enumerate(lines):
        if l.strip() in ("PMCODE", "DRVCODE", "FACECODE", "STUBCODE"):
            c[l.strip()] = lines[i + 1].strip()
    return c

def eth_call_raw(to, data, block, ov=None):
    p = [{"from": FROM, "to": to, "data": data, "gas": hex(30_000_000)}, block]
    if ov is not None: p.append(ov)
    return rpc("eth_call", p)

def channel_id(tok, block):
    local = sh("cast", "keccak", sh("cast", "abi-encode", f"f({DESC_T},address,uint256)", DESC.format(tok=tok), RES, str(CHAIN)))
    data = sh("cast", "calldata", "computeChannelId(address,address,address,address,bytes32,address,bytes32)", D, PM, D, tok, SALT, S, H)
    r = eth_call_raw(RES, data, block)
    return local, r.get("result"), r

def digest(cid, c, block):
    r = eth_call_raw(RES, sh("cast", "calldata", "getVoucherDigest(bytes32,uint96)", cid, str(c)), block)
    dom = sh("cast", "keccak", sh("cast", "abi-encode", "f(bytes32,bytes32,bytes32,uint256,address)",
             sh("cast", "keccak", "EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"),
             sh("cast", "keccak", "TIP20 Channel Reserve"), sh("cast", "keccak", "1"), str(CHAIN), RES))
    sh_ = sh("cast", "keccak", sh("cast", "abi-encode", "f(bytes32,bytes32,uint96)", sh("cast", "keccak", "Voucher(bytes32 channelId,uint96 cumulativeAmount)"), cid, str(c)))
    local = sh("cast", "keccak", "0x1901" + dom[2:] + sh_[2:])
    return local, r.get("result")

def sign(dg, key=KEY):
    return sh("cast", "wallet", "sign", "--no-hash", "--private-key", key, dg)

def op(kind, data="0x"): return sh("cast", "abi-encode", "f(uint8,bytes)", str(kind), data)
SNAP, SYNC, PMSETTLE, TAKEALL = (op(0), op(1), op(2), op(3))
def raw(cd): return op(4, cd)
def xfer(a): return op(5, sh("cast", "abi-encode", "f(uint256)", str(a)))

def packed(settled, deposit, close_at=0, logical=1, commit=0):
    return h32(settled | (deposit << 96) | (close_at << 192) | (logical << 224) | (commit << 232))

class Ctx: pass

def build(tok, a, dep, block, ts, sigs):
    x = Ctx(); x.tok = tok; x.desc = DESC.format(tok=tok)
    cd = lambda sig, *args: sh("cast", "calldata", sig, *args)
    x.settle = lambda c, key=KEY: raw(cd(f"settle({DESC_T},uint96,bytes)", x.desc, str(c), sigs[(c, key)]))
    x.close = lambda c, cap: raw(cd(f"close({DESC_T},uint96,uint96,bytes)", x.desc, str(c), str(cap), sigs.get((c, KEY), "0x")))
    x.withdraw = raw(cd(f"withdraw({DESC_T})", x.desc))
    x.reqclose = raw(cd(f"requestClose({DESC_T})", x.desc))
    x.topup = lambda v: raw(cd(f"topUp({DESC_T},uint96)", x.desc, str(v)))
    x.open = raw(cd("open(address,address,address,uint96,bytes32,address)", PM, D, tok, str(dep), SALT, S))
    return x

def scenarios(x, a, dep, ts):
    A2 = 2 * a
    ready = ts - 1000  # close requested more than CLOSE_GRACE_PERIOD (900 s) ago
    # name: (closeRequestedAt injected, pre, mid, post, expected attacker net change)
    return {
        "A_settle_in_window_then_close": (0, [SNAP], [SYNC, x.settle(a), SNAP, PMSETTLE, TAKEALL], [x.close(a, a), SNAP], 0),
        "B_double_settle": (0, [SNAP], [SYNC, x.settle(a), x.settle(a), x.settle(A2), SNAP, PMSETTLE, TAKEALL], [x.settle(A2), x.close(A2, A2), SNAP], 0),
        "C_stale_voucher": (0, [SNAP], [SYNC, x.settle(A2), x.settle(a), SNAP, PMSETTLE, TAKEALL], [x.close(a, a), x.close(A2, A2), SNAP], 0),
        "D_close_before_settle": (0, [SNAP], [SYNC, x.close(a, a), SNAP, PMSETTLE, TAKEALL, x.settle(a), x.withdraw], [SNAP], 0),
        "E_withdraw_after_window": (ready, [SNAP], [SYNC, x.settle(a), SNAP, PMSETTLE, TAKEALL], [x.withdraw, x.settle(A2), x.withdraw, SNAP], 0),
        "F_withdraw_inside_window": (ready, [SNAP], [SYNC, x.settle(a), x.withdraw, x.settle(A2), SNAP, PMSETTLE, TAKEALL], [SNAP], 0),
        "G_settle_before_sync_donation": (0, [SNAP, x.settle(a)], [SYNC, PMSETTLE, TAKEALL], [x.close(a, a), SNAP], -a),
        "H_close_capture_below_voucher": (0, [SNAP], [SYNC, x.close(A2, a), SNAP, PMSETTLE, TAKEALL], [SNAP], 0),
        "I_wrong_signer": (0, [SNAP], [SYNC, x.settle(a, BADKEY), PMSETTLE, TAKEALL], [x.close(0, 0), SNAP], 0),
        "J_topup_requestclose_in_window": (0, [SNAP], [SYNC, x.settle(a), x.reqclose, x.topup(a), x.topup(0), SNAP, PMSETTLE, TAKEALL], [x.close(a, a), SNAP], 0),
        "K_live_open_probe": (None, [SNAP, x.open], [], [SNAP], 0),
    }

def parse(vals):
    snaps, ev, i = [], [], 0
    while i < len(vals):
        t = vals[i]
        if t == 1000: snaps.append(vals[i + 1:i + 7]); ev.append(("snap", vals[i + 1:i + 7])); i += 7
        elif t == 1001: ev.append(("sync",)); i += 1
        elif t == 1002: ev.append(("pmsettle", vals[i + 1])); i += 2
        elif t == 1003: ev.append(("take", vals[i + 1])); i += 2
        elif t == 1004: ev.append(("raw", vals[i + 1], hex(vals[i + 2]))); i += 3
        elif t == 1005: ev.append(("xfer", vals[i + 1])); i += 2
        elif t == 1006: ev.append(("enddelta", vals[i + 1])); i += 2
        else: ev.append(("?", t)); i += 1
    return snaps, ev

MAXU = 2 ** 256 - 1
def endow(s):
    d, p, r, settled, dep, _ = s
    return d + ((dep - settled) if dep not in (0, MAXU) else 0)

def check(snaps, ev, expected_net, real_reserve=True):
    """Invariant checks. E = attacker pathUSD + refundable channel balance (deposit - settled).
    1) E_end - E_start <= 0 and == expected_net; 2) PM balance never ends below its start (honest claims);
    3) each credit equals the PM balance rise since sync and never exceeds what left the attacker's endowment
    irrecoverably; 4) conservation D+PM+RES when the reserve is the real precompile; 5) final delta 0."""
    bad = []
    if len(snaps) < 2: return ["missing snapshots"]
    s0, s1 = snaps[0], snaps[-1]
    net = endow(s1) - endow(s0)
    if net > 0: bad.append(f"INV1 attacker net +{net}")
    if net != expected_net: bad.append(f"attacker net {net} != expected {expected_net}")
    if s1[1] < s0[1]: bad.append(f"INV2 PM balance {s0[1]} -> {s1[1]} below honest claims")
    credits = sum(e[1] for e in ev if e[0] == "pmsettle")
    gone = endow(s0) - (endow(s1) - sum(e[1] for e in ev if e[0] == "take"))  # value given up before takes
    if credits > gone: bad.append(f"credit {credits} > attacker irrecoverable outflow {gone}")
    if real_reserve and (s0[0] + s0[1] + s0[2]) != (s1[0] + s1[1] + s1[2]):
        bad.append("conservation D+PM+RES broken")
    for e in ev:
        if e[0] == "enddelta" and e[1] != 0: bad.append(f"nonzero end delta {e[1]}")
    return bad

def main():
    hd, log, outp = sys.argv[1:4]
    a = int(sys.argv[sys.argv.index("--amount") + 1]) if "--amount" in sys.argv else 1_000_000
    face, stub = "--face" in sys.argv, "--stub" in sys.argv
    dep = 5 * a + 3
    c = codes(log)
    blk = rpc("eth_getBlockByNumber", [sys.argv[sys.argv.index("--block") + 1] if "--block" in sys.argv else "latest", False])["result"]
    block, ts = blk["number"], int(blk["timestamp"], 16)
    tok = FACE if face else PATHUSD
    res_addr = STUB if stub else RES
    lid, rid, rr = channel_id(tok, block)
    cid = lid
    out = {"block": int(block, 16), "timestamp": ts, "t14Active": ts >= 1796742000, "amount": a, "deposit": dep,
           "token": tok, "reserve": res_addr, "signer": S, "expiringNonceHash": H,
           "channelIdLocal": lid, "channelIdPrecompile": rid, "cases": {}}
    sigs = {}
    for cc in (a, 2 * a):
        for key in (KEY, BADKEY):
            ld, rd = digest(cid, cc, block)
            if key == KEY: out.setdefault("digests", {})[str(cc)] = {"local": ld, "precompile": rd}
            sigs[(cc, key)] = sign(ld, key)
    x = build(tok, a, dep, block, ts, sigs)
    B0, HON = 10 ** 15, 7 * 10 ** 12
    total = 0
    only = [s for s in sys.argv if s.startswith("--only=")]
    for name, (close_at, pre, mid, post, exp) in scenarios(x, a, dep, ts).items():
        if only and name not in only[0][7:].split(","): continue
        if (face or stub) and name not in ("A_settle_in_window_then_close",): continue
        ov = {PM: {"code": c["PMCODE"]}, D: {"code": c["DRVCODE"]}}
        if face:
            ov[FACE] = {"code": c["FACECODE"], "stateDiff": {mslot(D, 0): h32(B0), mslot(PM, 0): h32(10 ** 30)}}
            pre, mid, post = [SNAP], [SNAP, SYNC, xfer(a), PMSETTLE, TAKEALL], [SNAP]
        else:
            res_bal_now = int(eth_call_raw(PATHUSD, sh("cast", "calldata", "balanceOf(address)", res_addr), block)["result"], 16)
            extra = 2 * dep if stub else dep
            diff = {mslot(D, 9): h32(B0), mslot(PM, 9): h32(HON)}
            if close_at is not None or stub:
                diff[mslot(res_addr, 9)] = h32(res_bal_now + extra)
            ov[PATHUSD] = {"stateDiff": diff}
            if close_at is not None:
                ov[res_addr] = {"stateDiff": {mslot(cid, 0): packed(0, dep, close_at)}}
                if stub: ov[res_addr]["code"] = c["STUBCODE"]
        data = sh("cast", "calldata", "run(address,address,address,bytes32,bytes[],bytes[],bytes[])", PM, tok, res_addr, cid,
                  "[" + ",".join(pre) + "]", "[" + ",".join(mid) + "]", "[" + ",".join(post) + "]")
        r = eth_call_raw(D, data, block, ov)
        if "result" not in r:
            out["cases"][name] = {"error": r.get("error")}; print(name, r.get("error")); total += 1; continue
        dec = sh("cast", "abi-decode", "f()(uint256[])", r["result"])
        vals = [int(v.split(" ")[0]) for v in dec.strip("[]").split(", ")] if dec != "[]" else []
        snaps, ev = parse(vals)
        if name.startswith("K_"):
            # open probe: no injected channel; only conservation D+PM+RES and that the deposit left D exactly
            s0, s1 = snaps[0], snaps[-1]
            opened = ev[1][1] == 1
            bad = [] if (s0[0] + s0[1] + s0[2]) == (s1[0] + s1[1] + s1[2]) and (s0[0] - s1[0]) == (dep if opened else 0) else ["open probe accounting"]
        else:
            bad = check(snaps, ev, exp, real_reserve=not (face or stub))
        total += len(bad)
        out["cases"][name] = {"events": ev, "violations": bad}
        print(name, json.dumps(ev), bad)
    out["violationCount"] = total
    json.dump(out, open(outp, "w"), indent=1, default=str)
    print("channelId local/precompile:", lid, rid)
    print("digests:", out.get("digests"))
    print("violations:", total)

main()
