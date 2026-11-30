"""Fetch header + receipts for a list of blocks from one host; write JSON lines for gotrie.
usage: fetch_blocks.py <host> <out.jsonl> <block> [<block> ...]   or   --file <blocks.json>"""
import sys, json, time
from vrpc import *
host, outp = sys.argv[1], sys.argv[2]
if sys.argv[3] == "--file": blocks = json.load(open(sys.argv[4]))
else: blocks = [int(x, 0) for x in sys.argv[3:]]
done = set()
try:
    for line in open(outp):
        done.add(int(json.loads(line)["tag"].split(":")[1]))
except FileNotFoundError: pass
f = open(outp, "a"); B = int(__import__("os").environ.get("BATCH", "5"))
todo = [b for b in blocks if b not in done]
for i in range(0, len(todo), B):
    chunk = todo[i:i + B]
    reqs = []
    for b in chunk: reqs += [("eth_getBlockByNumber", [hex(b), False]), ("eth_getBlockReceipts", [hex(b)])]
    try: res = batch(host, reqs)
    except Exception as e:
        res = []
        for b in chunk:
            try: res += [call(host, "eth_getBlockByNumber", [hex(b), False], tries=3), call(host, "eth_getBlockReceipts", [hex(b)], tries=3)]
            except Exception as e2:
                res += [None, None]; open(outp + ".failed", "a").write(f"{b}\t{str(e2)[:120]}\n")
    for j, b in enumerate(chunk):
        if res[2 * j] is None or res[2 * j + 1] is None: continue
        f.write(json.dumps({"tag": f"{host}:{b}", "header": res[2 * j], "receipts": res[2 * j + 1]}) + "\n")
    f.flush()
    time.sleep(float(__import__("os").environ.get("PAUSE", "0.2")))
print(host, "fetched", len(todo), "skipped", len(done))
