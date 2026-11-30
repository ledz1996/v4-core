"""Plant faults into saved raw material and count how many the checks catch. Offline; no network.
Material: raw/receipts/block-83195653.json (header and receipts), raw/recon/proof-*.json, raw/blockscout/0x50e07d10-raw-trace.json."""
import sys, json, copy, random; sys.path.insert(0, "scripts")
from lib import *
from anchor import verify_proof, rlp_decode
import segment as S, tracecheck as T
random.seed(4040)
N = 83195653; TX = "0x50e07d1014d805130a41e56d0ff292851a7e19cf1c32cb8a890d1fb1d9758d49"
PM = S.PM; COP = "0x8a567e2ae79ca692bd748ab832081c45de4041ea"
blk = json.load(open(f"raw/receipts/block-{N}.json")); hd0, rc0 = blk["header"], blk["receipts"]
hdrs = json.load(open(f"raw/recon/headers-{N}.json"))
txrow = next(r for r in json.load(open("out/cip64-pm-txs.json")) if r["tx"] == TX)
txj = {"feeCurrency": txrow["feeCurrency"], "from": txrow["sender"], "gas": None}
rec = json.load(open("raw/recon/reconcile-0x50e07d10.json")); txj["gas"] = hex(rec["gasLimit"])
def root_ok(hd, rc): return h(index_trie_root([S.enc_receipt(r) for r in rc])) == hd["receiptsRoot"]
def hash_ok(hd): return h(header_hash(hd)) == hd["hash"]
def seg_ok(rc):
    me = next(r for r in rc if r["transactionHash"] == TX); return S.seg(txj, me, hd0["miner"]).get("ok", False)
def proof_val(tok, who, n, mutate=None, root=None):
    pr = json.load(open(f"raw/recon/proof-{tok[2:10]}-{who[2:10]}-{n}.json"))
    ap = [hx(x) for x in pr["accountProof"]]; sp = [hx(x) for x in pr["storageProof"][0]["proof"]]
    if mutate: mutate(ap, sp)
    acct = verify_proof(hx(root or hdrs[str(n)]["stateRoot"]), hx(tok), ap); f, _ = rlp_decode(acct)
    v = verify_proof(f[2], hx(pr["storageProof"][0]["key"] if len(pr["storageProof"][0]["key"]) == 66 else rec["tokens"][tok]["accounts"][who]["slot"]), sp)
    return int.from_bytes(rlp_decode(v)[0], "big") if v else 0
def lognet(rc, tok, who):
    net = 0
    for r in rc:
        for l in r["logs"]:
            t = S.tr(l) if l["address"].lower() == tok else None
            if t: net += (t[2] if t[1] == who else 0) - (t[2] if t[0] == who else 0)
    return net
def me_i(rc): return next(i for i, r in enumerate(rc) if r["transactionHash"] == TX)
results = []
def plant(name, caught_by, caught): results.append({"fault": name, "caughtBy": caught_by if caught else None, "caught": bool(caught)})
# baseline must be clean
base = root_ok(hd0, rc0) and hash_ok(hd0) and seg_ok(rc0) and proof_val(COP, PM, N) - proof_val(COP, PM, N - 1) == lognet(rc0, COP, PM)
assert base, "baseline not clean"
# 1 amount of the transfer into the PoolManager changed by one unit
rc = copy.deepcopy(rc0); l = next(l for l in rc[me_i(rc)]["logs"] if l["address"].lower() == COP and PM[2:] in l["topics"][2]); l["data"] = hex(int(l["data"], 16) + 1)
plant("transfer amount to PoolManager +1 in the receipt", "receipts root", not root_ok(hd0, rc))
plant("same, with the receipts root check switched off", "proven balance delta vs log sum", proof_val(COP, PM, N) - proof_val(COP, PM, N - 1) != lognet(rc, COP, PM))
# 2 debit log removed
rc = copy.deepcopy(rc0); rc[me_i(rc)]["logs"].pop(0)
plant("debit log removed", "receipts root", not root_ok(hd0, rc)); plant("same, root check off", "segmenter debit.isFirstLog", not seg_ok(rc))
# 3 a credit log moved into the main call
rc = copy.deepcopy(rc0); L = rc[me_i(rc)]["logs"]; L.insert(3, L.pop(len(L) - 3))
plant("credit mint moved between two main-call logs", "receipts root", not root_ok(hd0, rc)); plant("same, root check off", "segmenter", not seg_ok(rc))
# 4 a credit transfer that names the PoolManager (fee recipient replaced by the PoolManager)
rc = copy.deepcopy(rc0); L = rc[me_i(rc)]["logs"]; L[-1]["topics"][2] = "0x" + "0" * 24 + PM[2:]
plant("fee credit paid to the PoolManager", "receipts root", not root_ok(hd0, rc)); plant("same, root check off", "segmenter debitCredit.neverNamePM and balance check", (not seg_ok(rc)) and proof_val(COP, PM, N) - proof_val(COP, PM, N - 1) != lognet(rc, COP, PM))
# 5 no credit at all
rc = copy.deepcopy(rc0); L = rc[me_i(rc)]["logs"]; del L[-3:]
plant("credit logs missing", "receipts root", not root_ok(hd0, rc)); plant("same, root check off", "segmenter credit.present", not seg_ok(rc))
# 6 gasUsed in the receipt changed (cumulative gas)
rc = copy.deepcopy(rc0); rc[me_i(rc)]["cumulativeGasUsed"] = hex(int(rc[me_i(rc)]["cumulativeGasUsed"], 16) + 1)
plant("cumulativeGasUsed +1", "receipts root", not root_ok(hd0, rc))
# 7 receipt base fee field changed
rc = copy.deepcopy(rc0); rc[me_i(rc)]["baseFee"] = hex(int(rc[me_i(rc)]["baseFee"], 16) + 1)
plant("receipt baseFee +1", "receipts root", not root_ok(hd0, rc)); plant("same, root check off", "segmenter fee arithmetic", not seg_ok(rc))
# 8 header fields
for fld in ("stateRoot", "receiptsRoot", "parentHash", "timestamp"):
    hd = dict(hd0); v = bytearray(hx(hd[fld])); v[-1] ^= 1; hd[fld] = "0x" + v.hex().lstrip("0") if fld == "timestamp" else h(bytes(v))
    plant(f"header {fld} altered by one bit", "header hash", not hash_ok(hd))
# 9 proofs
def m_acc(ap, sp): b = bytearray(ap[-1]); b[-1] ^= 1; ap[-1] = bytes(b)
def m_sto(ap, sp): b = bytearray(sp[-1]); b[-1] ^= 1; sp[-1] = bytes(b)
def m_mid(ap, sp): b = bytearray(sp[len(sp) // 2]); b[5] ^= 0x10; sp[len(sp) // 2] = bytes(b)
for nm, m in (("account proof leaf bit flipped", m_acc), ("storage proof leaf (the balance) altered by one", m_sto), ("storage proof inner node altered", m_mid)):
    try: proof_val(COP, PM, N, m); plant(nm, "proof walk", False)
    except Exception: plant(nm, "proof walk", True)
try: proof_val(COP, PM, N, root=hdrs[str(N - 1)]["stateRoot"]); plant("proof of block N offered against the state root of N-1", "proof walk", False)
except Exception: plant("proof of block N offered against the state root of N-1", "proof walk", True)
# 10 random single-byte corruptions of receipt log data across the block
hit = 0; trials = 200
for _ in range(trials):
    rc = copy.deepcopy(rc0); cands = [(i, j) for i, r in enumerate(rc) for j, l in enumerate(r["logs"]) if len(l["data"]) > 4]
    i, j = random.choice(cands); d = bytearray(hx(rc[i]["logs"][j]["data"])); k = random.randrange(len(d)); d[k] ^= 1 << random.randrange(8); rc[i]["logs"][j]["data"] = h(bytes(d))
    hit += not root_ok(hd0, rc)
plant(f"{trials} random one-bit changes of log data in the block (seed 4040)", "receipts root", hit == trials); results[-1]["caughtCount"] = hit
# 11 trace faults
tr0 = T.fetch(TX)
def tr_ok(d):
    import os
    orig = T.fetch; T.fetch = lambda tx: d
    try: return T.analyse(TX, txrow["feeCurrency"])["ok"]
    finally: T.fetch = orig
assert tr_ok(tr0)
def find(n, pred):
    if pred(n): return n
    for c in n.get("calls") or []:
        r = find(c, pred)
        if r: return r
d = copy.deepcopy(tr0); un = find(d, lambda n: (n.get("input") or "")[:10] == "0x91dd7346")
un["calls"].insert(3, {"type": "CALL", "from": "0x" + "0" * 40, "to": COP, "input": "0x6a30b253" + "00" * 256, "output": "0x", "value": "0x0"})
plant("creditGasFees frame placed between sync and settle in the trace", "trace T1 and T2", not tr_ok(d))
d = copy.deepcopy(tr0); st = find(d, lambda n: (n.get("input") or "")[:10] == "0x11da60b4"); b = st["calls"][0]; b["output"] = hex(int(b["output"], 16) + 1)
plant("settle balance read +1 in the trace", "trace T2 paid == R1 - R0", not tr_ok(d))
d = copy.deepcopy(tr0); st = find(d, lambda n: (n.get("input") or "")[:10] == "0x11da60b4"); st["output"] = hex(int(st["output"], 16) + 5)
plant("settle return value (paid) +5 in the trace", "trace T2", not tr_ok(d))
d = copy.deepcopy(tr0); un = find(d, lambda n: (n.get("input") or "")[:10] == "0x91dd7346")
un["calls"].insert(4, {"type": "CALL", "from": "0x1111111111111111111111111111111111111111", "to": COP, "input": "0x40c10f19" + "00" * 12 + PM[2:] + "00" * 31 + "07", "output": "0x", "value": "0x0"})
plant("a mint to the PoolManager by a third party between sync and settle, balance reads left unchanged", "trace T2 otherStateCallsToCurrency", not tr_ok(d))
# 12 the kind the harness cannot catch, stated as a planted fault: a rise and an equal fall of the PoolManager balance between two
#    takes of another token, with no log, no frame and no balance read. Nothing in the saved material changes, so nothing can fire.
plant("unlogged +x then -x on the PoolManager balance inside the block, outside any PoolManager balance read", None, False)
caught = sum(r["caught"] for r in results)
json.dump({"seed": 4040, "block": N, "tx": TX, "planted": len(results), "caught": caught, "results": results}, open("out/faults.json", "w"), indent=1)
for r in results: print("caught " if r["caught"] else "MISSED ", r["fault"], "<-", r["caughtBy"])
print(caught, "of", len(results))
