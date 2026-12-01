#!/usr/bin/env python3
"""Entry points that could raise the PoolManager's native balance on Arc (cycle 48). Read-only eth_calls.

 1. face.balanceOf(x) against floor(native(x)/1e12) for balances set by state override (and against the
    planted reference ceil(native/1e12): must differ);
 2. the native coin authority precompile (0x1800..0000) called by an ordinary address: mint / burn / transfer;
 3. plain value to the face, and to this checkout's PoolManager ABI (no receive / fallback);
 4. this checkout's PoolManager artifact: payable functions.
Run: python3 -I entry_points.py
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcrpc import rpc, call, word, WORK

FACE = "0x3600000000000000000000000000000000000000"
NCA = "0x1800000000000000000000000000000000000000"
PM = "0x8366a39CC670B4001A1121B8F6A443A643e40951"
ORD = "0x00000000000000000000000000000000c0ffee48"
U = 10**12
L = "rpc_5042_entry.jsonl"


def sig(s):
    return subprocess.run(["cast", "sig", s], capture_output=True, text=True).stdout.strip()


def main():
    blk = rpc("eth_blockNumber", [], log=L)["result"]
    res = {"block": blk}
    rng = random.Random(4802)
    vals = [0, 1, U - 1, U, U + 1, 2 * U - 1, 2 * U, 10**18, 10**18 + 999999999999, 2**64, 2**96 + 5, 2**128 - 1,
            2749344372702863201075096] + [rng.randrange(0, 10**rng.randrange(1, 31)) for _ in range(27)]
    rows, agree_floor, agree_ceil = [], 0, 0
    for i, v in enumerate(vals):
        a = "0x%040x" % (0xc0de480000 + i)
        r = call(FACE, sig("balanceOf(address)") + word(int(a, 16)), blk, override={a: {"balance": hex(v)}}, log=L)
        got = int(r["result"], 16) if "result" in r else None
        rows.append({"native": v, "face": got, "floor": v // U})
        agree_floor += got == v // U
        agree_ceil += got == -(-v // U)
    res["balanceOf"] = {"cases": len(vals), "equal_floor": agree_floor, "equal_planted_ceil": agree_ceil, "rows": rows}

    # 2. precompile called by an ordinary address (funded by override)
    ov = {ORD: {"balance": hex(10**24)}}
    pre = {}
    for name, data in (("mint(pm,1)", sig("mint(address,uint256)") + word(int(PM, 16)) + word(1)),
                       ("burn(ord,1)", sig("burn(address,uint256)") + word(int(ORD, 16)) + word(1)),
                       ("transfer(ord,pm,1)", sig("transfer(address,address,uint256)") + word(int(ORD, 16)) + word(int(PM, 16)) + word(1)),
                       ("totalSupply()", sig("totalSupply()"))):
        r = rpc("eth_call", [{"from": ORD, "to": NCA, "data": data}, blk, ov], log=L)
        pre[name] = r.get("result") or r.get("error")
    res["native_coin_authority_from_ordinary"] = pre

    # 3. face: sub-unit amounts do not exist in its interface; value to the face is refused
    r = rpc("eth_call", [{"from": ORD, "to": FACE, "value": "0x1", "data": "0x"}, blk, ov], log=L)
    res["value_to_face"] = r.get("result") or r.get("error")
    r = rpc("eth_call", [{"from": ORD, "to": FACE, "value": "0x1",
                          "data": sig("transfer(address,uint256)") + word(int(PM, 16)) + word(0)}, blk, ov], log=L)
    res["value_with_face_transfer"] = r.get("result") or r.get("error")
    # face.transfer(x, 1) from ORD moves exactly 1e12 wei: checked in live_ledger.py (FACE_IN / take(face)).

    # 4. this checkout's PoolManager ABI
    art = json.load(open(os.path.join(WORK, "tree", "out", "PoolManager.sol", "PoolManager.json")))
    res["poolmanager_abi"] = {
        "payable": sorted(x["name"] for x in art["abi"] if x.get("stateMutability") == "payable"),
        "receive_or_fallback": [x["type"] for x in art["abi"] if x["type"] in ("receive", "fallback")],
    }
    json.dump(res, open(os.path.join(WORK, "results", "entry_points.json"), "w"), indent=1)
    slim = dict(res)
    slim["balanceOf"] = {k: v for k, v in res["balanceOf"].items() if k != "rows"}
    print(json.dumps(slim, indent=1))


if __name__ == "__main__":
    main()
