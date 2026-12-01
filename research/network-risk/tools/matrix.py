"""The plant matrix: the scoreboard of the review game described in GAME.md.

Rows are behaviours of src/ that no test pins. Columns are the assumptions A1 to A14 of ASSUMPTIONS.md.
A cell is unknown, harmless or plant. Unknown is the default and is not stored.

Usage:
  matrix.py summary
      Counts and the decided cells.
  matrix.py next
      The undecided cells, row by row.
  matrix.py set <row> <assumption> <harmless|plant|unknown> --cycle N --observation "..." [--grade A|B|C|D]
               [--networks "42220,137"] [--path "..."] [--verifier "..."]
      Record a decision. harmless needs the observation, plant needs --path, and a network grade of D is refused
      for anything but unknown, as GAME.md rules.
  matrix.py md
      Write PLANT-MATRIX.md, the board as a table.
"""
import json, os, sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = f"{R}/state/plant-matrix.json"


def load(): return json.load(open(P))


def save(m):
    with open(P, "w") as f: json.dump(m, f, indent=1, ensure_ascii=False); f.write("\n")


def counts(m):
    total = len(m["rows"]) * len(m["columns"]); c = {"harmless": 0, "plant": 0}
    for v in m["cells"].values():
        if v["value"] in c: c[v["value"]] += 1
    c["unknown"] = total - c["harmless"] - c["plant"]; c["total"] = total
    return c


def summary(m):
    c = counts(m)
    print(f"{c['unknown']} unknown, {c['harmless']} harmless, {c['plant']} plant, of {c['total']} cells ({len(m['rows'])} rows by {len(m['columns'])} assumptions)")
    for k, v in sorted(m["cells"].items(), key=lambda kv: kv[1].get("cycle", 0)):
        if v["value"] != "unknown": print(f"  cycle {v.get('cycle')}: {k} = {v['value']}" + (f" [{v['grade']}]" if v.get("grade") else ""))


def md(m):
    c = counts(m); cols = [x["id"] for x in m["columns"]]
    o = ["# Plant matrix", "", f"The scoreboard of the review game in `GAME.md`. {c['unknown']} cells unknown, {c['harmless']} harmless, {c['plant']} plant, of {c['total']}. Generated from `state/plant-matrix.json` by `tools/matrix.py md`.", "",
         "A dot is an undecided cell. H is harmless: an observation showed that an ordinary account cannot take or freeze other users' funds through that line where the assumption fails. P is plant: the path is written down.", "",
         "| Row | Lines | " + " | ".join(cols) + " |", "|---|---|" + "---|" * len(cols)]
    mark = {"harmless": "H", "plant": "**P**"}
    for r in m["rows"]:
        o.append(f"| {r['title']} | " + ", ".join(f"`{x}`" for x in r["lines"]) + " | " + " | ".join(mark.get(m["cells"].get(f"{r['id']}|{a}", {}).get("value"), "·") for a in cols) + " |")
    o += ["", "## Assumptions", ""] + [f"- {x['id']}: {x['title']}" for x in m["columns"]]
    dec = [(k, v) for k, v in m["cells"].items() if v["value"] != "unknown"]
    if dec:
        o += ["", "## Decided cells", ""]
        for k, v in sorted(dec, key=lambda kv: kv[1].get("cycle", 0)):
            row, a = k.split("|")
            o += [f"### {row} under {a}: {v['value']} (cycle {v.get('cycle')})", "", v.get("observation", "")]
            if v.get("path"): o += ["", "Path: " + v["path"]]
            if v.get("networks"): o += ["", "Networks: " + ", ".join(map(str, v["networks"])) + (f". Grade of the network half: {v['grade']}." if v.get("grade") else "")]
            if v.get("verifier"): o += ["", "Verifier: " + v["verifier"]]
            o.append("")
    open(f"{R}/PLANT-MATRIX.md", "w").write("\n".join(o) + "\n")


if __name__ == "__main__":
    a = sys.argv[1:]; m = load()
    if a[:1] == ["summary"]: summary(m)
    elif a[:1] == ["md"]: md(m); summary(m)
    elif a[:1] == ["next"]:
        for r in m["rows"]:
            und = [c["id"] for c in m["columns"] if m["cells"].get(f"{r['id']}|{c['id']}", {}).get("value", "unknown") == "unknown"]
            print(f"{r['id']}: {' '.join(und)}")
    elif a[:1] == ["set"] and len(a) >= 4:
        row, col, val = a[1], a[2], a[3]; o = {}
        i = 4
        while i < len(a): o[a[i][2:]] = a[i + 1]; i += 2
        if row not in [r["id"] for r in m["rows"]] or col not in [c["id"] for c in m["columns"]]: sys.exit("unknown row or assumption")
        if val not in ("harmless", "plant", "unknown"): sys.exit("value must be harmless, plant or unknown")
        if val != "unknown" and not o.get("observation"): sys.exit("a decided cell needs --observation with the balances")
        if val == "plant" and not o.get("path"): sys.exit("plant needs --path")
        if val != "unknown" and o.get("grade") == "D": sys.exit("a network grade of D leaves the cell unknown")
        cell = {"value": val, "cycle": int(o.get("cycle", 0)), "observation": o.get("observation", "")}
        for k in ("grade", "path", "verifier"):
            if o.get(k): cell[k] = o[k]
        if o.get("networks"): cell["networks"] = [int(x) for x in o["networks"].split(",") if x.strip()]
        m["cells"][f"{row}|{col}"] = cell; save(m); md(m); summary(m)
    else: print(__doc__); sys.exit(2)
