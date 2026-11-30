"""Faults planted into the verifier's own checks (vlib.py), on live material fetched for the purpose.
Usage: python3 selftest_faults.py out/selftest_faults.json   Seed 4042."""
import sys, json, copy, random
import vlib as v
random.seed(4042)
U, RC = "https://celo.drpc.org", "https://celo-rpc.publicnode.com"
N = 83195653; COP = "0x8a567e2ae79ca692bd748ab832081c45de4041ea"; PM = "0x288dc841a52fca2707c6947b3a777c5e56cd87bc"
key = v.k(bytes(12) + v.hx(PM) + (5).to_bytes(32, "big"))
h = v.rpc(U, "eth_getBlockByNumber", [hex(N), False], tries=8); rc0 = v.rpc(RC, "eth_getBlockReceipts", [hex(N)])
p = v.rpc(U, "eth_getProof", [COP, ["0x" + key.hex()], hex(N)], tries=8)
def val(ap, sp, root):
    a = v.prove_account(root, v.hx(COP), ap); return v.prove_slot(a["storageRoot"], key, sp)
ap0, sp0, root0 = p["accountProof"], p["storageProof"][0]["proof"], v.hx(h["stateRoot"])
base = val(ap0, sp0, root0); assert base == 12051489198210032216735109 and v.header_hash(h).hex() == h["hash"][2:] and v.receipts_root(rc0).hex() == h["receiptsRoot"][2:]
res = []
def plant(name, caught): res.append({"fault": name, "caught": bool(caught)})
def flip(hexs, i, pos=-1):
    b = bytearray(v.hx(hexs[i])); b[pos] ^= 1; out = list(hexs); out[i] = "0x" + b.hex(); return out
def try_val(ap, sp, root):
    try: return val(ap, sp, root) != base
    except Exception: return True
plant("storage leaf value changed by one bit", try_val(ap0, flip(sp0, len(sp0) - 1), root0))
plant("storage inner node changed by one bit", try_val(ap0, flip(sp0, len(sp0) // 2, 7), root0))
plant("account leaf changed by one bit", try_val(flip(ap0, len(ap0) - 1), sp0, root0))
plant("account proof top node changed by one bit", try_val(flip(ap0, 0, 9), sp0, root0))
plant("proof offered against a state root changed by one bit", try_val(ap0, sp0, bytes([root0[0] ^ 1]) + root0[1:]))
plant("storage proof with its last node dropped", try_val(ap0, sp0[:-1], root0))
plant("two storage proof nodes swapped", try_val(ap0, [sp0[1], sp0[0]] + sp0[2:], root0))
for fld in ("stateRoot", "receiptsRoot", "parentHash", "timestamp", "extraData", "withdrawalsRoot", "requestsHash"):
    hh = dict(h); b = bytearray(v.hx(hh[fld])); b[-1] ^= 1; hh[fld] = "0x" + b.hex()
    plant("header %s changed by one bit" % fld, v.header_hash(hh).hex() != h["hash"][2:])
rc = copy.deepcopy(rc0); rc[0], rc[1] = rc[1], rc[0]; plant("two receipts swapped", v.receipts_root(rc).hex() != h["receiptsRoot"][2:])
rc = copy.deepcopy(rc0); i = next(i for i, r in enumerate(rc) if len(r["logs"]) > 2); rc[i]["logs"][0], rc[i]["logs"][1] = rc[i]["logs"][1], rc[i]["logs"][0]
plant("two logs of one receipt swapped", v.receipts_root(rc).hex() != h["receiptsRoot"][2:])
rc = copy.deepcopy(rc0); rc[i]["logs"][0]["topics"][-1] = "0x" + "00" * 12 + PM[2:]; plant("a log recipient replaced by the PoolManager", v.receipts_root(rc).hex() != h["receiptsRoot"][2:])
rc = copy.deepcopy(rc0); rc[i]["type"] = "0x2" if rc[i]["type"] != "0x2" else "0x7b"; plant("receipt type changed", v.receipts_root(rc).hex() != h["receiptsRoot"][2:])
hit = 0
for _ in range(100):
    rc = copy.deepcopy(rc0); c = [(a, b) for a, r in enumerate(rc) for b, l in enumerate(r["logs"]) if len(l["data"]) > 4]; a, b = random.choice(c)
    d = bytearray(v.hx(rc[a]["logs"][b]["data"])); d[random.randrange(len(d))] ^= 1 << random.randrange(8); rc[a]["logs"][b]["data"] = "0x" + d.hex()
    hit += v.receipts_root(rc).hex() != h["receiptsRoot"][2:]
plant("100 random one bit changes of log data (seed 4042)", hit == 100)
# fields outside the consensus encoding: the check cannot see them
rc = copy.deepcopy(rc0); rc[i]["from"] = PM; plant("receipt JSON field 'from' replaced (not part of the receipt encoding)", v.receipts_root(rc).hex() != h["receiptsRoot"][2:])
rc = copy.deepcopy(rc0); rc[0]["transactionHash"], rc[1]["transactionHash"] = rc[1]["transactionHash"], rc[0]["transactionHash"]
plant("transactionHash fields of two receipts swapped (not part of the receipt encoding)", v.receipts_root(rc).hex() != h["receiptsRoot"][2:])
out = {"seed": 4042, "block": N, "hash": h["hash"], "planted": len(res), "caught": sum(r["caught"] for r in res), "results": res,
       "cannotCatch": "A change to a receipt field that the consensus encoding does not cover (from, to, transactionHash, effectiveGasPrice, logIndex). The sender used by the debit rule comes from such a field; a wrong sender makes a receipt fail the rule, so the error is toward a false alarm. Binding the sender would need the transactions root and signature recovery, which was not done."}
json.dump(out, open(sys.argv[1], "w"), indent=1)
for r in res: print("caught " if r["caught"] else "MISSED ", r["fault"])
print(out["caught"], "of", out["planted"])
