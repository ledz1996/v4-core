"""Pick Elysium blocks from raw/ely_logs.json: every block with a Donate or Initialize log, the blocks with a ModifyLiquidity
that removes liquidity, then by score (capture.score), then random blocks with seed 41041. Writes out/ely_targets.json."""
import json, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import capture
T = capture.topics()
d = json.load(open(os.path.join(HERE, "..", "raw", "ely_logs.json")))
by = {}
for l in d["logs"]: by.setdefault(int(l["blockNumber"], 16), []).append(l)
names = {n: [T.get(l["topics"][0], "?") for l in v] for n, v in by.items()}
pick = []
def add(n, why):
    if n not in [p[0] for p in pick]: pick.append((n, why))
for n in sorted(by):
    if "Donate" in names[n]: add(n, "Donate")
for n in sorted(by):
    if "Initialize" in names[n] and len([p for p in pick if p[1] == "Initialize"]) < 2: add(n, "Initialize")
rem = [n for n in sorted(by) if any(T.get(l["topics"][0]) == "ModifyLiquidity" and int(l["data"][2 + 128:2 + 192], 16) >> 255 for l in by[n])]
for n in rem[-6:]: add(n, "ModifyLiquidity removal")
add_ = [n for n in sorted(by) if "ModifyLiquidity" in names[n] and n not in rem]
for n in add_[-2:]: add(n, "ModifyLiquidity addition")
rnd = random.Random(41041); rest = [n for n in sorted(by) if n not in [p[0] for p in pick]]
for n in rnd.sample(rest, 10): add(n, "random seed 41041")
json.dump({"seed": 41041, "fromLogs": [d["from"], d["to"]], "targets": pick}, open(os.path.join(HERE, "..", "out", "ely_targets.json"), "w"), indent=1)
print(len(pick), pick)
