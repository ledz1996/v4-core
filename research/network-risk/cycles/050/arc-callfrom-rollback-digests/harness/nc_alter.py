#!/usr/bin/env python3
"""cycle 050 negative control 2: hand-altered stored digests. Takes one in-window case of a stored window file and
writes three altered copies to results/nc_altered.json (no RPC):
  alt1  case, mark 2, field count (1)                 += 1   -> expected L and T
  alt2  twin, mark 903, field native(A) (13)          += 1   -> expected T only
  alt3  case, mark 903, field claim(A,native) (20)    += 1   -> expected T and V (value above start is not reached by
                                                               +1 wei only if start>end; also checked)
usage: python3 -I harness/nc_alter.py <window json> <out json>
"""
import copy
import json
import sys

TM = 0xD16E5700000001


def bump(raw, mark_id, field, by=1):
    w = [int(x, 16) for x in raw]
    hits = [i for i in range(len(w) - 1) if w[i] == TM and w[i + 1] == mark_id]
    assert len(hits) == 1, hits
    w[hits[0] + 2 + field] += by
    return [hex(x) for x in w]


src, dst = sys.argv[1:3]
d = json.load(open(src))
c = [x for x in d["stored"] if x["inWindow"]][len(d["stored"]) // 2]
out = dict(d)
alts = []
a = copy.deepcopy(c); a["name"] = "ALT1/case/mark2/count+1"; a["case"]["raw"] = bump(a["case"]["raw"], 2, 1); alts.append(a)
a = copy.deepcopy(c); a["name"] = "ALT2/twin/mark903/native(A)+1"; a["twin"]["raw"] = bump(a["twin"]["raw"], 903, 13); alts.append(a)
a = copy.deepcopy(c); a["name"] = "ALT3/case/mark903/claim(A,native)+10^15"; a["case"]["raw"] = bump(a["case"]["raw"], 903, 20, 10**15); alts.append(a)
a = copy.deepcopy(c); a["name"] = "UNALTERED/" + c["name"]; alts.append(a)
out["stored"] = alts
json.dump(out, open(dst, "w"), indent=0)
print("source case", c["name"], "->", [x["name"] for x in alts])
