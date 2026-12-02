"""List every TSTORE (0x5d) in the PoolManager runtime with its source file:line from the source map.
usage: python3 -I tstore_sites.py <tree>/out  > results/tstore_sites.txt
Prints no hash or length of the bytecode (HUNT.md rule 11)."""
import glob
import json
import os
import sys

out = sys.argv[1]
art = json.load(open(os.path.join(out, "PoolManager.sol", "PoolManager.json")))
code = bytes.fromhex(art["deployedBytecode"]["object"][2:])
smap = art["deployedBytecode"]["sourceMap"].split(";")
bi = json.load(open(glob.glob(os.path.join(out, "build-info", "*.json"))[0]))
id2path = {int(k): v for k, v in bi["source_id_to_path"].items()}
tree = os.path.dirname(os.path.abspath(out))

# decode instructions
ins = []
pc = 0
while pc < len(code):
    op = code[pc]
    ins.append((pc, op))
    pc += 1 + (op - 0x5f if 0x60 <= op <= 0x7f else 0)

# expand source map
s = l = f = 0
entries = []
for e in smap:
    parts = e.split(":")
    if len(parts) > 0 and parts[0] != "":
        s = int(parts[0])
    if len(parts) > 1 and parts[1] != "":
        l = int(parts[1])
    if len(parts) > 2 and parts[2] != "":
        f = int(parts[2])
    entries.append((s, l, f))

cache = {}


def line_of(path, off):
    if path not in cache:
        cache[path] = open(os.path.join(tree, path), "rb").read()
    return cache[path][:off].count(b"\n") + 1


want = {2783, 8969, 9128, 12704}
for i, (pc, op) in enumerate(ins):
    if op == 0x5d or pc in want:
        s, l, f = entries[i] if i < len(entries) else (0, 0, -1)
        path = id2path.get(f, "?")
        ln = line_of(path, s) if path != "?" else 0
        print(f"pc {pc:6d} op 0x{op:02x} {path}:{ln}" + ("  <- brief site" if pc in want else ""))
