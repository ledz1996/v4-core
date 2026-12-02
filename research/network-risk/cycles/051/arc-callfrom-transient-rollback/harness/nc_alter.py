#!/usr/bin/env python3
"""cycle 051 negative control 2: hand-altered stored digests (no RPC). From one in-window case of a stored series file:
  ALT1  case mark 2 reserves (field 3) := R - a                    -> expected L, T
  ALT2  case mark 2 syncedCurrency (field 2) := T                   -> expected L, T
  ALT3  twin mark 3 reserves (field 3) += 1                         -> expected T
  ALT4  case S3 settletake record credit := a                       -> expected C
  UNALTERED copy                                                    -> passes
usage: python3 -I harness/nc_alter.py <series json> <out json>
"""
import copy
import json
import sys

TM, TA = 0xD16E5700000001, 0xAC7000000000002


def setf(raw, mark_id, field, fn):
    w = [int(x, 16) for x in raw]
    hits = [i for i in range(len(w) - 1) if w[i] == TM and w[i + 1] == mark_id]
    assert len(hits) == 1, hits
    w[hits[0] + 2 + field] = fn(w[hits[0] + 2 + field])
    return [hex(x) for x in w]


def set_credit(raw, v):
    w = [int(x, 16) for x in raw]
    hits = [i for i in range(len(w) - 3) if w[i] == TA and w[i + 1] == 0x11]
    assert len(hits) == 1, hits
    w[hits[0] + 3] = v
    return [hex(x) for x in w]


src, dst = sys.argv[1:3]
d = json.load(open(src))
win = [x for x in d["stored"] if x.get("region") == "window"]
c = win[len(win) // 2]
T, Ra, a = int(d["tok"], 16), d["R"] - d["a"], d["a"]
alts = []
x = copy.deepcopy(c); x["name"] = "ALT1/case/mark2/reserves:=R-a"; x["case"]["raw"] = setf(x["case"]["raw"], 2, 3, lambda _: Ra); alts.append(x)
x = copy.deepcopy(c); x["name"] = "ALT2/case/mark2/syncedCurrency:=T"; x["case"]["raw"] = setf(x["case"]["raw"], 2, 2, lambda _: T); alts.append(x)
x = copy.deepcopy(c); x["name"] = "ALT3/twin/mark3/reserves+1"; x["twin"]["raw"] = setf(x["twin"]["raw"], 3, 3, lambda v: v + 1); alts.append(x)
x = copy.deepcopy(c); x["name"] = "ALT4/case/S3credit:=a"; x["case"]["raw"] = set_credit(x["case"]["raw"], a); alts.append(x)
x = copy.deepcopy(c); x["name"] = "UNALTERED/" + c["name"]; alts.append(x)
out = dict(d)
out["stored"] = alts
json.dump(out, open(dst, "w"), indent=0)
print("source case", c["name"], "->", [y["name"] for y in alts])
