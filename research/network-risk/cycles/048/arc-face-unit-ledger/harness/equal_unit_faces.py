#!/usr/bin/env python3
"""Equal-unit faces: balanceOf(x) against the native balance of x on Celo, Polygon, Optimism, Zora
(read-only eth_call with a balance override on a scratch address). Run: python3 -I equal_unit_faces.py"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcrpc
from arcrpc import rpc, word, WORK

book = {e["chainId"]: e for e in json.load(open(os.path.join(WORK, "..", "..", "..", "state", "networks.json")))["networks"]}
FACES = {42220: "0x471EcE3750Da237f93B8E339c536989b8978a438", 137: "0x0000000000000000000000000000000000001010",
         10: "0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000", 7777777: "0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000"}
SCR = "0x00000000000000000000000000000000c0de4848"
out = {}
for cid, face in FACES.items():
    e = book[cid]
    arcrpc.RPC = e["rpc"]
    L = "rpc_%d_face.jsonl" % cid
    row = {"network": e["name"], "face": face, "cases": []}
    c = rpc("eth_getCode", [face, "latest"], log=L)
    row["faceCodeLen"] = (len(c.get("result", "0x")) - 2) // 2 if "result" in c else c
    dec = rpc("eth_call", [{"to": face, "data": "0x313ce567"}, "latest"], log=L)
    row["decimals"] = int(dec["result"], 16) if dec.get("result") not in (None, "0x") else dec.get("error") or dec.get("result")
    for v in (0, 1, 10**12 - 1, 10**18 + 123456789012345):
        r = rpc("eth_call", [{"to": face, "data": "0x70a08231" + word(int(SCR, 16))}, "latest", {SCR: {"balance": hex(v)}}], log=L)
        got = int(r["result"], 16) if r.get("result") not in (None, "0x") else None
        row["cases"].append({"native": v, "face": got, "equal": got == v, "err": r.get("error")})
    pm = e["poolManager"]
    nb = rpc("eth_getBalance", [pm, "latest"], log=L)
    fb = rpc("eth_call", [{"to": face, "data": "0x70a08231" + word(int(pm, 16))}, "latest"], log=L)
    row["poolManager"] = {"native": nb.get("result"), "face": fb.get("result") or fb.get("error")}
    row["all_equal"] = all(x["equal"] for x in row["cases"])
    out[cid] = row
    print(json.dumps(row))
json.dump(out, open(os.path.join(WORK, "results", "equal_unit_faces.json"), "w"), indent=1)
