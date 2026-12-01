#!/usr/bin/env python3
"""Verifier live run (cycle 47, verify-precompile-sweep-1). Read-only RPC only.

Each scenario is one contract-creation eth_call (no `to`): the init code is this checkout's compiled
LiveRun (tree/out/V1Actors.sol/LiveRun.json, default profile) plus constructor arguments. The constructor
deploys this checkout's PoolManager inside the call, plays the scenario against the network's real face
contract and returns its observations as the call result. The only state override is the native balance
of the scratch sender. Nothing is sent to any network.

Run:  python3 -I live_run.py            (from the harness directory, after `forge build` in ../tree)
"""
import hashlib
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.dirname(HERE)
ART = os.path.join(WORK, "tree", "out", "V1Actors.sol", "LiveRun.json")
RAW = os.path.join(WORK, "raw")
RES = os.path.join(WORK, "results")

SENDER = "0x00000000000000000000000000000000c0ffee47"  # scratch sender, balance overridden
NETS = {
    "arc": {
        "chainId": 5042,
        "rpc": "https://rpc.mainnet.arc.io",
        "face": "0x3600000000000000000000000000000000000000",
        "unit": 10**12,
        "pm": "0x8366a39CC670B4001A1121B8F6A443A643e40951",
    },
    "celo": {
        "chainId": 42220,
        "rpc": None,  # filled from state/networks.json (address book)
        "face": "0x471EcE3750Da237f93B8E339c536989b8978a438",
        "unit": 1,
        "pm": None,
    },
}

FIELDS = [
    "chainId", "faceDecimals", "pmNative0", "pmFace0", "feed", "attacker0", "attacker1", "attackOk",
    "settleCredit", "pmNative1", "pmFace1", "honestClaim", "fullWithdrawOk", "honestNativeAfterFull",
    "restWithdrawOk", "honestNativeEnd", "honestClaimEnd", "pmNativeEnd", "attackGas", "baseFee",
]
BOOLS = {"attackOk", "fullWithdrawOk", "restWithdrawOk"}

_id = 0


def rpc(net, method, params):
    global _id
    _id += 1
    body = {"jsonrpc": "2.0", "id": _id, "method": method, "params": params}
    req = urllib.request.Request(
        NETS[net]["rpc"], data=json.dumps(body).encode(),
        headers={"content-type": "application/json", "user-agent": "verifier/1"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read().decode()
    ans = json.loads(text)
    # raw log: request with the init code shortened to its hash, full response
    logged = json.loads(json.dumps(body))
    for p in logged["params"]:
        if isinstance(p, dict) and isinstance(p.get("data"), str) and len(p["data"]) > 400:
            d = p["data"]
            p["data"] = "<%d bytes, sha256 %s, tail %s>" % (
                (len(d) - 2) // 2, hashlib.sha256(bytes.fromhex(d[2:])).hexdigest()[:16], d[-320:])
    with open(os.path.join(RAW, "rpc_%s.jsonl" % NETS[net]["chainId"]), "a") as f:
        f.write(json.dumps({"t": int(time.time()), "request": logged, "response": ans}) + "\n")
    time.sleep(0.4)
    return ans


def word(v):
    return "%064x" % v


def run(net, block, initcode, honest, mode, rounds):
    n = NETS[net]
    args = word(int(n["face"], 16)) + word(n["unit"]) + word(honest) + word(mode) + word(rounds)
    value = honest + 20 * n["unit"]
    call = {"from": SENDER, "data": initcode + args, "value": hex(value), "gas": hex(25_000_000)}
    override = {SENDER: {"balance": hex(value + 10**24)}}
    ans = rpc(net, "eth_call", [call, block, override])
    if "result" not in ans:
        return {"error": ans.get("error")}
    out = ans["result"][2:]
    if len(out) != 64 * len(FIELDS):
        return {"error": "unexpected result length %d" % (len(out) // 2), "raw": ans["result"][:200]}
    o = {}
    for i, k in enumerate(FIELDS):
        v = int(out[64 * i:64 * i + 64], 16)
        o[k] = bool(v) if k in BOOLS else v
    o["attackerNet"] = o["attacker1"] - o["attacker0"]
    o["pmLoss"] = o["pmNative0"] - o["pmNative1"]
    # claim the honest holder still has after withdrawing everything the manager could pay
    o["honestUnbackedEnd"] = o["honestClaimEnd"]
    if o["attackOk"] and o["feed"]:
        rounds = rounds or 1
        o["gasPerRound"] = o["attackGas"] // rounds
    return o


def face_probe(net, block, addrs):
    n = NETS[net]
    rows = []
    for a in addrs:
        bal = int(rpc(net, "eth_getBalance", [a, block])["result"], 16)
        data = "0x70a08231" + word(int(a, 16))
        fb = int(rpc(net, "eth_call", [{"to": n["face"], "data": data}, block])["result"], 16)
        rows.append({"address": a, "native": bal, "face": fb, "floor": bal // n["unit"],
                     "remainder": bal % n["unit"], "faceEqualsFloor": fb == bal // n["unit"]})
    return rows


def main():
    art = json.load(open(ART))
    initcode = art["bytecode"]["object"]
    book = json.load(open(os.path.join(WORK, "..", "..", "..", "state", "networks.json")))
    for e in book["networks"]:
        if e.get("chainId") == 42220:
            NETS["celo"]["rpc"] = e["rpc"]
            NETS["celo"]["pm"] = e["poolManager"]
    out = {"initcodeBytes": (len(initcode) - 2) // 2,
           "initcodeSha256": hashlib.sha256(bytes.fromhex(initcode[2:])).hexdigest(), "networks": {}}
    scenarios = [
        ("single_5e11", 5 * 10**11, 0, 0),
        ("single_1p5e18_plus_777000000001", 15 * 10**17 + 777000000001, 0, 0),
        ("control_one_wei_short_5e11", 5 * 10**11, 1, 0),
        ("control_one_wei_short_1p5e18", 15 * 10**17 + 777000000001, 1, 0),
        ("control_no_attack", 15 * 10**17 + 777000000001, 3, 0),
        ("many_25_rounds_no_initial_remainder", 10**18, 2, 25),
        ("many_100_rounds_no_initial_remainder", 10**18, 2, 100),
    ]
    which = sys.argv[1:] or ["arc", "celo"]
    for net in which:
        n = NETS[net]
        cid = int(rpc(net, "eth_chainId", [])["result"], 16)
        assert cid == n["chainId"], cid
        head = rpc(net, "eth_getBlockByNumber", ["latest", False])["result"]
        block = head["number"]
        gp = int(rpc(net, "eth_gasPrice", [])["result"], 16)
        r = {"block": block, "blockHash": head["hash"], "baseFeePerGas": int(head.get("baseFeePerGas", "0x0"), 16),
             "gasPrice": gp, "faceCodeLen": (len(rpc(net, "eth_getCode", [n["face"], block])["result"]) - 2) // 2}
        r["faceProbe"] = face_probe(net, block, [n["pm"], SENDER, head["miner"],
                                                 "0x000000000022D473030F116dDEE9F6B43aC78BA3"])
        r["scenarios"] = {}
        for name, honest, mode, rounds in scenarios:
            r["scenarios"][name] = run(net, block, initcode, honest, mode, rounds)
            print(net, name, json.dumps(r["scenarios"][name]))
        out["networks"][net] = r
    path = os.path.join(RES, "live_run.json")
    prev = {}
    if os.path.exists(path):
        prev = json.load(open(path)).get("networks", {})
    prev.update(out["networks"])
    out["networks"] = prev
    json.dump(out, open(path, "w"), indent=1)
    print("wrote", path)


if __name__ == "__main__":
    main()
