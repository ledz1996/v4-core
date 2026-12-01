#!/usr/bin/env python3
"""Verifier live harness (cycle 48, verify-arc-face-unit-ledger-1). Read-only.

Places this checkout's compiled PoolManager runtime (immutable patched to the scratch address) and the
verifier's actors at scratch addresses with eth_call state overrides on Arc, and runs the claimed sequence
against Arc's real native face 0x3600...0000. Nothing is deployed, nothing is sent.

usage: python3 -I harness/v_live.py <tree/out> <results dir> <raw dir>
"""
import hashlib
import json
import random
import sys
import time
import urllib.request

RPC = "https://rpc.mainnet.arc.io"
FACE = "0x3600000000000000000000000000000000000000"
UNIT = 10**12
OUT, RES, RAW = sys.argv[1], sys.argv[2], sys.argv[3]

_id = 0
_log = open(RAW + "/rpc_log.jsonl", "a")


def rpc(method, params, keep=True):
    global _id
    _id += 1
    body = json.dumps({"jsonrpc": "2.0", "id": _id, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json", "User-Agent": "rpc-client"})
    time.sleep(0.35)
    with urllib.request.urlopen(req, timeout=120) as r:
        ans = json.loads(r.read())
    if keep:
        short = json.dumps(params)
        if len(short) > 600:
            short = short[:200] + "...<%d chars, sha256 %s>" % (len(short), hashlib.sha256(short.encode()).hexdigest()[:16])
        _log.write(json.dumps({"method": method, "params": short, "answer": ans}) + "\n")
        _log.flush()
    return ans


def scratch(label):
    return "0x" + hashlib.sha256(("verify-arc-face-unit-ledger-1/" + label).encode()).hexdigest()[:40]


def art(path):
    return json.load(open(OUT + "/" + path))


def runtime(path, self_addr=None):
    a = art(path)
    code = bytearray.fromhex(a["deployedBytecode"]["object"][2:])
    refs = a["deployedBytecode"].get("immutableReferences", {})
    n = 0
    for _, places in refs.items():
        for pl in places:
            assert pl["length"] == 32 and self_addr is not None
            code[pl["start"]:pl["start"] + 32] = bytes(12) + bytes.fromhex(self_addr[2:])
            n += 1
    return "0x" + code.hex(), n


def word(v):
    if isinstance(v, str):
        v = int(v, 16)
    return "%064x" % v


def words(hexstr):
    h = hexstr[2:]
    return [int(h[i:i + 64], 16) for i in range(0, len(h), 64)]


NAMES = ["pm0", "skim0", "claim0", "facePm0", "attackOk", "runGas", "pm1", "skim1", "claim1", "facePm1",
         "rounds", "creditedSum", "creditedMin", "creditedMax", "roundsGas", "settleGas", "plainPushOk",
         "lock", "nonzeroDeltaCount", "syncedCurrency", "fullWithdrawOk", "restWithdrawOk", "lastWeiWithdrawOk",
         "pm2", "claim2", "saverNative2"]

M, SAVER, SKIM, RELAY, ORCH, EOA = (scratch(x) for x in ("manager", "saver", "skim", "relay", "orch", "eoa"))
pm_code, npatch = runtime("PoolManager.sol/PoolManager.json", M)
assert npatch >= 1, "the manager's no-delegatecall immutable was not found"
saver_code, _ = runtime("VActors.sol/Saver.json")
skim_code, _ = runtime("VActors.sol/Skim.json")
relay_code, _ = runtime("VActors.sol/Relay.json")
orch_code, _ = runtime("VLive.sol/Orch.json")
GO = art("VLive.sol/Orch.json")["methodIdentifiers"]["go((address,address,address,address,address,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256))"]
BALANCE_OF = "70a08231"


def scenario(block, mode, n, first_take, first_push, take, push, deposit, flt, pm_dust=0, relay_override=None, face=FACE):
    data = "0x" + GO + "".join(word(x) for x in (M, SAVER, SKIM, RELAY, face, mode, n, first_take, first_push, take, push, deposit, flt))
    over = {
        M: {"code": pm_code, "balance": hex(pm_dust)},
        SAVER: {"code": saver_code, "balance": "0x0"},
        SKIM: {"code": skim_code, "balance": "0x0"},
        RELAY: {"code": relay_override or relay_code, "balance": "0x0"},
        ORCH: {"code": orch_code, "balance": hex(deposit + flt)},
        EOA: {"balance": hex(10**21)},
    }
    ans = rpc("eth_call", [{"from": EOA, "to": ORCH, "data": data, "gas": hex(29_000_000)}, block, over])
    if "result" not in ans:
        return {"error": ans.get("error")}
    w = words(ans["result"])
    assert w[0] == 32 and w[1] == 26, w[:2]
    return dict(zip(NAMES, w[2:]))


def main():
    res = {"rpc": RPC, "scratch": {"manager": M, "saver": SAVER, "skim": SKIM, "relay": RELAY, "orch": ORCH, "eoa": EOA},
           "managerImmutablePatches": npatch,
           "managerRuntimeSha256": hashlib.sha256(bytes.fromhex(pm_code[2:])).hexdigest(),
           "managerRuntimeBytes": len(pm_code) // 2 - 1}
    res["chainId"] = int(rpc("eth_chainId", [])["result"], 16)
    head = rpc("eth_getBlockByNumber", ["latest", False])["result"]
    block = head["number"]
    res["block"] = block
    res["baseFeePerGas"] = int(head["baseFeePerGas"], 16)
    res["blockGasLimit"] = int(head["gasLimit"], 16)
    res["gasPrice"] = int(rpc("eth_gasPrice", [])["result"], 16)
    res["clientVersion"] = rpc("web3_clientVersion", []).get("result")
    res["faceCodeBytes"] = len(rpc("eth_getCode", [FACE, block], keep=False)["result"]) // 2 - 1
    for a in (M, SAVER, SKIM, RELAY, ORCH, EOA):
        assert rpc("eth_getCode", [a, block])["result"] == "0x", "scratch address is in use"
        assert int(rpc("eth_getBalance", [a, block])["result"], 16) == 0

    # --- face read side: balanceOf(x) against floor(native/1e12); planted reference ceil must disagree ---
    probe = scratch("probe")
    vals = [0, 1, UNIT - 1, UNIT, UNIT + 1, 2 * UNIT - 1, 2 * UNIT, 863201075096, 10**18, 10**18 - 1,
            123456789012345678901, 2**96 + 12345]
    rnd = random.Random(4811)
    vals += [rnd.randrange(0, 10**rnd.randrange(1, 30)) for _ in range(20)]
    rows, floor_ok, ceil_ok = [], 0, 0
    for v in vals:
        ans = rpc("eth_call", [{"to": FACE, "data": "0x" + BALANCE_OF + word(probe)}, block, {probe: {"balance": hex(v)}}])
        got = int(ans["result"], 16)
        rows.append({"native": str(v), "balanceOf": str(got)})
        floor_ok += got == v // UNIT
        ceil_ok += got == -(-v // UNIT)
    res["face_balanceOf"] = {"cases": len(vals), "equalsFloor": floor_ok, "NEGCTL_equalsCeil": ceil_ok, "rows": rows}

    # --- the claimed sequence, three push mechanisms, 1 / 100 / 200 rounds ---
    dep = 10**18
    runs = {}
    for mode, name, flt in ((0, "bomb", 1), (1, "relay", 1), (4, "inline", 0)):
        for n in (1, 100, 200):
            runs["%s_%d" % (name, n)] = scenario(block, mode, n, 1, 1, 1, 1, dep, flt)
    # simplest form: complete the remainder the manager already has, no take first
    dust = 863201075096
    runs["existing_remainder"] = scenario(block, 0, 1, 0, UNIT - dust, 0, 0, dep, UNIT - dust, pm_dust=dust)
    # --- controls ---
    runs["CTL_no_push_100"] = scenario(block, 2, 100, 1, 1, 1, 1, dep, 1)
    runs["CTL_plain_value_call_100"] = scenario(block, 3, 100, 1, 1, 1, 1, dep, 1)
    runs["CTL_relay_does_not_forward_100"] = scenario(block, 1, 100, 1, 1, 1, 1, dep, 1, relay_override="0x00")
    runs["CTL_zero_rounds"] = scenario(block, 0, 0, 0, 0, 0, 0, dep, 1)
    # same sequence with a currency id that has no code on Arc: balanceOf has no return data, sync reverts
    runs["CTL_wrong_face_address"] = scenario(block, 0, 1, 1, 1, 1, 1, dep, 1, face=scratch("not-a-face"))
    res["runs"] = runs

    # --- derived figures ---
    d = {}
    for name in ("bomb", "relay", "inline"):
        a, b, c = runs[name + "_1"], runs[name + "_100"], runs[name + "_200"]
        d[name] = {
            "gain_1": a["skim1"] - a["skim0"], "gain_100": b["skim1"] - b["skim0"], "gain_200": c["skim1"] - c["skim0"],
            "managerLoss_100": b["pm0"] - b["pm1"],
            "marginalGasPerRound": (c["roundsGas"] - b["roundsGas"]) / 100,
            "settleGasRound0": b["settleGas"],
            "unbackedClaimAfterExit_100": b["claim2"] - b["pm2"],
        }
    bf = res["baseFeePerGas"]
    for name in d:
        g = d[name]["marginalGasPerRound"]
        d[name]["costPerRoundWei_at_baseFee"] = int(g * bf)
        d[name]["costOverGain_at_baseFee"] = g * bf / (UNIT - 1)
        d[name]["breakEvenBaseFeeWei"] = (UNIT - 1) / g
    d["breakEvenGasPerUnit_at_baseFee"] = (UNIT - 1) / bf
    res["derived"] = d
    json.dump(res, open(RES + "/v_live.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ("face_balanceOf",)}, indent=1))
    print("face balanceOf: %d cases, floor %d, ceil(NEGCTL) %d" % (len(vals), floor_ok, ceil_ok))


main()
