"""Does each panic location (file, line, column) taken from the binary land on an expression that can panic in a given
source tree? Used on the pinned sources (expected: all) and on other versions (expected: many misses), which measures
how well the locations tell versions apart.
usage: loccheck.py <locs.json> <ruint dir> <evm2 dir or raw base url> <label>"""
import json, os, re, subprocess, sys
# A location counts as a panic site when the column starts a token (not the middle of an identifier) and the text there is
# a call, a macro, an index expression or a division: the forms that carry a #[track_caller] location in Rust.
PAN = re.compile(r"^(\[|[A-Za-z_][A-Za-z0-9_:]*(::<[^>]*>)?\s*[(!\[]|[A-Za-z_0-9][\w.()\[\]:]* / )")
def check(locs, ruint_dir, evm2_dir):
    res = []
    for x in locs:
        f = x["file"]
        p = os.path.join(ruint_dir, f.split("ruint-1.21.1/")[1]) if "ruint-1.21.1/" in f else os.path.join(evm2_dir, f.split("/7c9f3b6/")[1])
        if not os.path.exists(p): res.append((x, "no such file")); continue
        ls = open(p).read().split("\n")
        if x["line"] > len(ls): res.append((x, "past end of file")); continue
        ln = ls[x["line"] - 1]; t = ln[x["col"] - 1:]; before = ln[x["col"] - 2:x["col"] - 1] if x["col"] > 1 else " "
        mid = (before.isalnum() or before == "_") and (t[:1].isalnum() or t[:1] == "_")
        res.append((x, None if (PAN.match(t) and not mid) else "no panic site: " + t[:50]))
    return res
if __name__ == "__main__":
    locs = json.load(open(sys.argv[1])); res = check(locs, sys.argv[2], sys.argv[3])
    for grp in ("ruint", "evm2"):
        g = [(x, e) for x, e in res if (grp == "ruint") == ("ruint-1.21.1/" in x["file"])]
        bad = [(x, e) for x, e in g if e]
        print(json.dumps({"label": sys.argv[4], "crate": grp, "locations": len(g), "onPanicSite": len(g) - len(bad), "misses": [[x["file"].split("/src/")[-1], x["line"], x["col"], e] for x, e in bad][:12]}), flush=True)
