#!/usr/bin/env python3
"""Lean attacker rounds measured on Arc inside one read-only eth_call each (cycle 48, arc-face-unit-ledger).

State overrides only: GasLauncher runtime at LAUNCH (nonce 1), LeanB/LeanC runtime and the 3-byte forwarder at
scratch addresses, and the scratch sender's balance. The manager is this checkout's compiled PoolManager,
deployed inside the call; the face is the network's real contract. Nothing is sent to the network.

Run: python3 -I live_lean.py   (after `forge build` in ../tree)
"""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcrpc import rpc, word, WORK

OUT = os.path.join(WORK, "tree", "out", "Lean.sol")
SENDER = "0x00000000000000000000000000000000c0ffee48"
LAUNCH = "0x00000000000000000000000000000000c0de0048"
FORWARDER = "0x00000000000000000000000000000000c0de0f48"
LEAN_B = "0x00000000000000000000000000000000c0de0b48"
LEAN_C = "0x00000000000000000000000000000000c0de0c48"
FIELDS = ["chainId", "baseFee", "variant", "rounds", "pmNative0", "pmFace0", "attacker0", "attacker1", "attackOk",
          "attackGas", "pmNative1", "honestClaim", "fullWithdrawOk", "restWithdrawOk", "honestClaimEnd"]
U = 10**12


def runtime(name):
    return json.load(open(os.path.join(OUT, name + ".json")))["deployedBytecode"]["object"]


def go(block, variant, rounds, honest, forwarder_code="0x5f35ff", gas=28_000_000):
    sel = subprocess.run(["cast", "sig", "go(uint256,uint256,uint256)"], capture_output=True, text=True).stdout.strip()
    data = sel + word(variant) + word(rounds) + word(honest)
    value = honest + rounds
    override = {
        SENDER: {"balance": hex(value + 10**24)},
        LAUNCH: {"code": runtime("GasLauncher"), "nonce": "0x1"},
        LEAN_B: {"code": runtime("LeanB")},
        LEAN_C: {"code": runtime("LeanC")},
        FORWARDER: {"code": forwarder_code},
    }
    ans = rpc("eth_call", [{"from": SENDER, "to": LAUNCH, "data": data, "value": hex(value), "gas": hex(gas)},
                           block, override], log="rpc_5042_lean.jsonl")
    if "result" not in ans:
        return {"error": ans.get("error") or ans}
    out = ans["result"][2:]
    if len(out) != 64 * len(FIELDS):
        return {"error": "unexpected length %d" % (len(out) // 2), "raw": ans["result"][:300]}
    o = {k: int(out[64 * i:64 * i + 64], 16) for i, k in enumerate(FIELDS)}
    o["attackerGain"] = o["attacker1"] - o["attacker0"]
    o["pmLoss"] = o["pmNative0"] - o["pmNative1"]
    return o


def main():
    head = rpc("eth_getBlockByNumber", ["latest", False], log="rpc_5042_lean.jsonl")["result"]
    block = head["number"]
    res = {"block": block, "blockHash": head["hash"], "baseFeePerGas": int(head["baseFeePerGas"], 16), "runs": {}}
    honest = 10**18
    for variant, name in ((0, "A_create_per_round"), (1, "B_forwarder"), (2, "C_reentrant_forwarder")):
        rows = {}
        for n in (1, 100, 200):
            rows[n] = go(block, variant, n, honest)
            print(name, n, json.dumps(rows[n]), flush=True)
        r = {"runs": rows}
        if all("error" not in rows[n] and rows[n]["attackOk"] for n in (100, 200)):
            g = (rows[200]["attackGas"] - rows[100]["attackGas"]) / 100
            r["marginalGasPerRound"] = g
            r["fixedGas_excl_intrinsic"] = rows[100]["attackGas"] - 100 * g
            r["gainPerRound"] = rows[100]["attackerGain"] // 100
            r["breakEvenBaseFeeWei"] = (U - 1) / g
        res["runs"][name] = r
    # controls: (1) 18-decimal expectation cannot be tested live (the face is what it is); instead
    # (2) variant B with a forwarder that does NOT forward (code STOP): settle credits nothing -> attack fails
    res["control_forwarder_stop"] = go(block, 1, 100, honest, forwarder_code="0x00")
    print("control_forwarder_stop", json.dumps(res["control_forwarder_stop"]))
    # (3) zero rounds: no gain, honest holder whole
    res["control_zero_rounds"] = go(block, 2, 0, honest)
    print("control_zero_rounds", json.dumps(res["control_zero_rounds"]))
    json.dump(res, open(os.path.join(WORK, "results", "live_lean.json"), "w"), indent=1)
    print("wrote results/live_lean.json")


if __name__ == "__main__":
    main()
