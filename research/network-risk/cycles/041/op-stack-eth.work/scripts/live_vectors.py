"""Send a tagged sample of the directed vectors to a chain as eth_call of init code (PUSH operands, opcode, return the word) and compare
with the Python reference. Usage: live_vectors.py <chainId> <rpc> <perTag> <seed> <out.json>"""
import sys, json, random, collections; sys.path.insert(0, "scripts")
from lib import *
import ref_eval
cid, url, per, seed, outp = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
OPC = {"ADD": 1, "MUL": 2, "SUB": 3, "DIV": 4, "SDIV": 5, "MOD": 6, "SMOD": 7, "ADDMOD": 8, "MULMOD": 9, "EXP": 0xa, "SIGNEXTEND": 0xb, "LT": 0x10, "GT": 0x11, "SLT": 0x12, "SGT": 0x13, "EQ": 0x14, "BYTE": 0x1a, "SHL": 0x1b, "SHR": 0x1c, "SAR": 0x1d}
lines = open("vec/directed-4102.txt").read().split("\n")[:-1]; tags = open("vec/directed-4102.txt.linetags").read().split("\n")[:-1]
by = collections.defaultdict(list)
for i, t in enumerate(tags): by[t].append(i)
rnd = random.Random(seed); pick = []
for t in sorted(by):
    k = per if not t.startswith(("R5", "R7", "R3", "R4 2x1 grid MOD", "R4 3x2 grid MOD")) else max(20, per // 5)
    if t in ("R4 2x1 grid", "R4 3x2 grid"): k = max(20, per // 5)
    pick += rnd.sample(by[t], min(k, len(by[t])))
def code(line):
    f = line.split(); ops = [int(x, 16) for x in f[1:]]
    return "0x" + "".join("7f" + format(x, "064x") for x in reversed(ops)) + format(OPC[f[0]], "02x") + "5f5260205ff3"
client0 = rpc(url, "web3_clientVersion", []); blk = rpc(url, "eth_getBlockByNumber", ["latest", False]); tag = blk["number"]
import os
BS = int(os.environ.get("BS", "10"))
bad = []; done = 0; clients = collections.Counter(); errs = 0
for k in range(0, len(pick), BS):
    idx = pick[k:k + BS]
    body = [{"jsonrpc": "2.0", "id": j, "method": "eth_call", "params": [{"data": code(lines[i]), "gas": hex(3000000)}, tag]} for j, i in enumerate(idx)]
    body.append({"jsonrpc": "2.0", "id": len(idx), "method": "web3_clientVersion", "params": []})
    d = None
    for t in range(8):
        try:
            d = post(url, body, timeout=90)
            if isinstance(d, list) and len(d) == len(body) and all("result" in x for x in d): break
            d = None
        except Exception as e: d = None
        time.sleep(0.7 * (t + 1))
        if t == 3: tag = "latest"
    if d is None: errs += len(idx); continue
    d.sort(key=lambda x: x["id"]); clients[d[-1]["result"]] += 1
    for i, x in zip(idx, d[:-1]):
        f = lines[i].split(); exp = format(ref_eval.ev(f[0], *[int(v, 16) for v in f[1:]]), "064x"); done += 1
        if x["result"][2:] != exp: bad.append({"line": i, "tag": tags[i], "vector": lines[i], "expected": exp, "got": x["result"]})
    time.sleep(0.05)
cnt = collections.Counter(tags[i] for i in pick)
json.dump({"chainId": int(cid), "rpc": url, "clientAtStart": client0, "clientsSeenPerBatch": dict(clients), "block": q(blk["number"]), "blockHash": blk["hash"], "seed": seed, "vectorsSent": len(pick), "answered": done, "unanswered": errs,
           "mismatches": len(bad), "examples": bad[:5], "perTag": dict(cnt)}, open(outp, "w"), indent=1)
print(cid, url, "sent", len(pick), "answered", done, "mismatches", len(bad), "clients", dict(clients))
