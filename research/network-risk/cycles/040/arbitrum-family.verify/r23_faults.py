"""Faults planted in the inputs of the verifier's own trie code (vk.py), to measure it.
One live proof and one live receipts list are fetched; each fault changes one byte or one field."""
import json, random
from vk import keccak, rpc, h2b, header_rlp, walk, rlp_dec, rlp_enc, trie_root, qty
R = random.Random(4004)
U = "https://arbitrum-one-rpc.publicnode.com"; pm = "0x360e68faccca8ca495c1b759fd9eee466db9fb32"
h = rpc(U, "eth_getBlockByNumber", ["latest", False]); tag = h["number"]
assert "0x" + keccak(header_rlp(h)).hex() == h["hash"]
pr = rpc(U, "eth_getProof", [pm, ["0x0", "0x1"], tag])
root = h2b(h["stateRoot"]); ap = [h2b(x) for x in pr["accountProof"]]
acct = walk(root, keccak(h2b(pm)), ap); sroot = rlp_dec(acct)[2]
sp = [h2b(x) for x in pr["storageProof"][0]["proof"]]
val = walk(sroot, keccak((0).to_bytes(32, "big")), sp)
res = {"block": int(tag, 16), "hash": h["hash"], "faults": []}
def tryproof(name, f):
    try:
        v = f(); caught = v != expect[name.split(":")[0]]
    except Exception as e: caught = True
    res["faults"].append({"fault": name, "caught": caught})
expect = {"account": acct, "storage": val, "header": h["hash"]}
for k in range(len(ap)):
    for _ in range(3):
        b = bytearray(ap[k]); i = R.randrange(len(b)); b[i] ^= 1 << R.randrange(8)
        mp = ap[:k] + [bytes(b)] + ap[k + 1:]
        tryproof(f"account: bit flip in node {k} byte {i}", lambda: walk(root, keccak(h2b(pm)), mp))
for k in range(len(sp)):
    for _ in range(3):
        b = bytearray(sp[k]); i = R.randrange(len(b)); b[i] ^= 1 << R.randrange(8)
        mp = sp[:k] + [bytes(b)] + sp[k + 1:]
        tryproof(f"storage: bit flip in node {k} byte {i}", lambda: walk(sroot, keccak((0).to_bytes(32, "big")), mp))
tryproof("account: node dropped", lambda: walk(root, keccak(h2b(pm)), ap[:-1]))
tryproof("account: nodes swapped", lambda: walk(root, keccak(h2b(pm)), [ap[1], ap[0]] + ap[2:]))
tryproof("storage: proof of slot 1 used for slot 0", lambda: walk(sroot, keccak((0).to_bytes(32, "big")), [h2b(x) for x in pr["storageProof"][1]["proof"]]))
tryproof("account: wrong root", lambda: walk(keccak(b"x"), keccak(h2b(pm)), ap))
for f in ("stateRoot", "receiptsRoot", "extraData", "mixHash", "gasUsed", "timestamp", "baseFeePerGas", "number"):
    h2 = dict(h); v = h2[f]; h2[f] = v[:-1] + ("0" if v[-1] != "0" else "1")
    tryproof(f"header: last nibble of {f} changed", lambda: "0x" + keccak(header_rlp(h2)).hex())
# receipts of a recent block with several receipts
n = int(tag, 16)
while True:
    rc = rpc(U, "eth_getBlockReceipts", [hex(n)])
    if len(rc) >= 3 and any(r["logs"] for r in rc): break
    n -= 1
hb = rpc(U, "eth_getBlockByNumber", [hex(n), False])
def root_of(rc):
    pairs = {}
    for i, r in enumerate(rc):
        logs = [[h2b(l["address"]), [h2b(t) for t in l["topics"]], h2b(l["data"])] for l in r["logs"]]
        body = rlp_enc([qty(r["status"]), qty(r["cumulativeGasUsed"]), h2b(r["logsBloom"]), logs]); ty = int(r.get("type", "0x0"), 16)
        pairs[rlp_enc(qty(hex(i)))] = body if ty == 0 else bytes([ty]) + body
    return "0x" + trie_root(pairs).hex()
assert root_of(rc) == hb["receiptsRoot"]
expect["receipts"] = hb["receiptsRoot"]
import copy
li = next(i for i, r in enumerate(rc) if r["logs"])
def mut(f):
    c = copy.deepcopy(rc); f(c); return c
def flipdata(c):
    d = c[li]["logs"][0]["data"]
    if len(d) > 2: c[li]["logs"][0]["data"] = d[:-1] + ("0" if d[-1] != "0" else "1")
    else: c[li]["logs"][0]["data"] = "0x01"
cases = {"status flipped": lambda c: c[li].__setitem__("status", "0x0" if c[li]["status"] == "0x1" else "0x1"),
         "log data nibble": flipdata,
         "log topic nibble": lambda c: c[li]["logs"][0]["topics"].__setitem__(0, c[li]["logs"][0]["topics"][0][:-1] + ("0" if c[li]["logs"][0]["topics"][0][-1] != "0" else "1")),
         "log removed": lambda c: c[li]["logs"].pop(),
         "log address nibble": lambda c: c[li]["logs"][0].__setitem__("address", c[li]["logs"][0]["address"][:-1] + ("0" if c[li]["logs"][0]["address"][-1] != "0" else "1")),
         "cumulative gas plus one": lambda c: c[0].__setitem__("cumulativeGasUsed", hex(int(c[0]["cumulativeGasUsed"], 16) + 1)),
         "two receipts swapped": lambda c: c.__setitem__(slice(0, 2), [c[1], c[0]]),
         "receipt dropped": lambda c: c.pop(),
         "type changed": lambda c: c[li].__setitem__("type", "0x1" if c[li].get("type") != "0x1" else "0x2"),
         "bloom bit": lambda c: c[li].__setitem__("logsBloom", c[li]["logsBloom"][:-1] + ("0" if c[li]["logsBloom"][-1] != "0" else "1"))}
for name, f in cases.items():
    tryproof("receipts: " + name, lambda: root_of(mut(f)))
res["receiptsBlock"] = n
res["planted"] = len(res["faults"]); res["caught"] = sum(1 for x in res["faults"] if x["caught"])
res["missed"] = [x["fault"] for x in res["faults"] if not x["caught"]]
json.dump(res, open("out/r23_faults.json", "w"), indent=1)
print(res["planted"], "planted", res["caught"], "caught; missed:", res["missed"])
