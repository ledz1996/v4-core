#!/usr/bin/env python3
"""cycle 049 / arc-callfrom-frames, rerun check (this session).

1. Re-judges every row of the earlier identity run (results/step1_identity_rows.json, block 0x2094bc4) with an
   independent rule written here: a row is a counterexample if V's claim / allowance / operator / delta moved,
   X gained claims, native or a delta, or the recorder saw any sender other than X.
2. Compares the rows decodable from the 6000-char prefixes of this session's rerun answers (raw/rerun/step1.jsonl,
   newer block) with the earlier rows of the same ids. Fields that hold the block number are masked.
3. Planted control: flips claim(VICTIM) in one earlier row and in one rerun row; the judge must flag both.

usage: python3 -I harness/recheck_step1.py <workdir>
"""
import json
import sys

W = sys.argv[1]
X = 0x4db56faeea655b9b32efa68c5c0ab9680a36cd36
COLS = ["id", "okMask", "retlen", "head", "rec.n", "rec.last", "claim(VICTIM)", "allowance(VICTIM,X)",
        "operator(VICTIM,X)", "claim(X)", "native(X)", "native(PM)", "delta(VICTIM)", "delta(X)"]


def bad(r):
    return (r["claim(VICTIM)"] != 1000 or r["allowance(VICTIM,X)"] or r["operator(VICTIM,X)"] or r["delta(VICTIM)"]
            or r["claim(X)"] or r["native(X)"] != 10 or r["native(PM)"] != 1000 or r["delta(X)"]
            or r["rec.last"] not in (0, X) or r["okMask"] == 0xBAD0BAD0)


old = json.load(open(W + "/results/step1_identity_rows.json"))
old = [{k: int(r[k]) if not isinstance(r[k], int) else r[k] for k in COLS} for r in old]
byid = {r["id"]: r for r in old}
out = {"earlierRows": len(old), "earlierCounterexamples": [r["id"] for r in old if bad(r)]}

# rerun prefixes
rows_new = {"identity": [], "identity-victim-batch": [], "no-victim-call": [], "NEGCTL-evilmc": []}
for line in open(W + "/raw/rerun/step1.jsonl"):
    d = json.loads(line)
    if d["method"] != "eth_call" or d["tag"] not in rows_new:
        continue
    a = d["answer"]
    i = a.find('"result": "0x')
    if i < 0:
        continue
    h = a[i + len('"result": "0x'):]
    h = h.split('"')[0].split("...")[0]
    ws = [int(h[k:k + 64], 16) for k in range(0, len(h) - 63, 64)]
    if d["tag"] == "identity-victim-batch":
        ws = ws[5:]  # (blockNumber, bytes[]) head; then the inner abi-encoded uint256[]
    if len(ws) < 2 or ws[0] != 32:
        continue
    body = ws[2:]
    for k in range(len(body) // 14):
        rows_new[d["tag"]].append(dict(zip(COLS, body[k * 14:(k + 1) * 14])))

cmp = {}
for tag, rs in rows_new.items():
    same = diff = 0
    diffs = []
    for r in rs:
        o = byid.get(r["id"])
        flagged = bad(r)
        if tag == "NEGCTL-evilmc":
            continue
        if o is None:
            continue
        keys = [k for k in COLS if k != "head"]
        hd = (r["head"], o["head"])
        # the head of an aggregate/blockAndAggregate return holds the block number: mask it
        eq = all(r[k] == o[k] for k in keys) and (hd[0] == hd[1] or (hd[0] > 0x2000000 and hd[1] > 0x2000000 and hd[0] < 1 << 40))
        if eq:
            same += 1
        else:
            diff += 1
            diffs.append({"id": r["id"], "new": r, "old": o})
    cmp[tag] = {"rowsDecoded": len(rs), "equalToEarlier": same, "differ": diff, "counterexamples": [r["id"] for r in rs if bad(r)],
                "diffs": diffs[:5]}
neg = rows_new["NEGCTL-evilmc"]
cmp["NEGCTL-evilmc"] = {"rowsDecoded": len(neg), "flagged": sum(1 for r in neg if bad(r)),
                        "flaggedVictimMoved": sum(1 for r in neg if r["claim(VICTIM)"] != 1000 or r["allowance(VICTIM,X)"] or r["operator(VICTIM,X)"])}
out["rerun"] = cmp

# planted control
o = dict(old[0]); o["claim(VICTIM)"] = 999
n = dict(rows_new["identity"][0]); n["rec.last"] = 0x3dd5443272b8539a9e52b90a0bd67dcddc2eb291
out["plantedControl"] = {"earlierRowFlagged": bool(bad(o)), "rerunRowFlagged": bool(bad(n))}
json.dump(out, open(W + "/results/recheck_step1.json", "w"), indent=1)
print(json.dumps(out, indent=1)[:4000])
