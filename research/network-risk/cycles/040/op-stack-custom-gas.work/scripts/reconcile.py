"""Reconcile, for one Celo block N that holds a type 0x7b transaction, the balances of the fee token and of every
other fee-directory token the PoolManager moved in that block, against the Transfer logs of the block.

What is tied to what:
  header N-1 and N: hash recomputed from the fields (keccak of the RLP) and compared with the hash two providers serve;
                    N.parentHash == hash(N-1).
  receipts of N:    receipts root recomputed with the trie writer of lib.py (no code shared with anchor.py) and compared
                    with the header. The log list used below is therefore the one the header commits to.
  balances:         storage words proven with anchor.verify_proof against the state roots of N-1 and N.
Usage: reconcile.py <txhash> <outdir>"""
import sys, json, os; sys.path.insert(0, "scripts")
from lib import *
from anchor import verify_proof, rlp_decode
A = "https://forno.celo.org"; B = os.environ.get("SECOND", "https://rpc.ankr.com/celo")
PM = "0x288dc841a52fca2707c6947b3a777c5e56cd87bc"
TR = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
fcd = json.load(open("out/fcd.json")); CUR = {r["feeCurrency"]: r for r in fcd["currencies"]}; TOK = {r["token"]: r for r in fcd["currencies"]}
txh, outdir = sys.argv[1], sys.argv[2]; os.makedirs(outdir, exist_ok=True)
res = {"tx": txh, "checks": {}, "ok": True}
def chk(name, cond, detail=None):
    res["checks"][name] = {"pass": bool(cond), "detail": detail}; res["ok"] &= bool(cond)
c0 = rpc(A, "web3_clientVersion", [])
tx = rpc(B, "eth_getTransactionByHash", [txh], accept_null=False)
N = q(tx["blockNumber"]); res.update(block=N, type=tx["type"], feeCurrency=tx.get("feeCurrency"), sender=tx["from"], to=tx["to"])
hd = {}
for n in (N - 1, N):
    a = rpc(A, "eth_getBlockByNumber", [hex(n), False], accept_null=False); b = rpc(B, "eth_getBlockByNumber", [hex(n), False], accept_null=False)
    hd[n] = a
    chk(f"header{n}.hashRecomputed", h(header_hash(a)) == a["hash"], a["hash"])
    chk(f"header{n}.secondProviderSame", b["hash"] == a["hash"] and b["stateRoot"] == a["stateRoot"] and b["receiptsRoot"] == a["receiptsRoot"] and h(header_hash(b)) == b["hash"])
chk("parentLink", hd[N]["parentHash"] == hd[N - 1]["hash"])
res["blockHash"] = hd[N]["hash"]; res["parentHash"] = hd[N - 1]["hash"]; res["stateRoot"] = hd[N]["stateRoot"]; res["parentStateRoot"] = hd[N - 1]["stateRoot"]; res["receiptsRoot"] = hd[N]["receiptsRoot"]
# receipts, from both providers, root recomputed
def enc_receipt(r):
    logs = [[hx(l["address"]), [hx(t) for t in l["topics"]], hx(l["data"])] for l in r["logs"]]
    f = [q(r["status"]), q(r["cumulativeGasUsed"]), hx(r["logsBloom"]), logs]
    t = q(r["type"])
    if t == 0x7e:
        if r.get("depositNonce") is not None: f.append(q(r["depositNonce"]))
        if r.get("depositReceiptVersion") is not None: f.append(q(r["depositReceiptVersion"]))
    if t == 0x7b and r.get("baseFee") is not None: f.append(q(r["baseFee"]))
    body = rlp(f)
    return body if t == 0 else bytes([t]) + body
rcA = rpc(A, "eth_getBlockReceipts", [hex(N)], accept_null=False, tries=10); rcB = rpc(B, "eth_getBlockReceipts", [hex(N)], accept_null=False, tries=10)
json.dump(rcA, open(f"{outdir}/receipts-{N}.json", "w")); json.dump({str(k): v for k, v in hd.items()}, open(f"{outdir}/headers-{N}.json", "w"))
rootA = h(index_trie_root([enc_receipt(r) for r in rcA])); rootB = h(index_trie_root([enc_receipt(r) for r in rcB]))
chk("receiptsRoot.recomputed.providerA", rootA == hd[N]["receiptsRoot"], rootA)
chk("receiptsRoot.recomputed.providerB", rootB == hd[N]["receiptsRoot"], rootB)
# without the baseFee field the root must NOT match when the block holds a 0x7b receipt (shows the field is committed)
def enc_nobf(r):
    r2 = dict(r); r2.pop("baseFee", None); return enc_receipt(r2)
res["receiptsRoot.withoutBaseFeeField"] = h(index_trie_root([enc_nobf(r) for r in rcA]))
res["types"] = [r["type"] for r in rcA]
# logs of the block
logs = [l for r in rcA for l in r["logs"]]
chk("logIndexContiguous", [q(l["logIndex"]) for l in logs] == list(range(len(logs))))
me = next(r for r in rcA if r["transactionHash"] == txh); mylogs = me["logs"]
res["gasUsed"] = q(me["gasUsed"]); res["gasLimit"] = q(tx["gas"]); res["effectiveGasPrice"] = q(me["effectiveGasPrice"]); res["receiptBaseFee"] = q(me["baseFee"]) if me.get("baseFee") else None; res["status"] = me["status"]
fc = tx["feeCurrency"].lower(); ftok = CUR[fc]["token"]; res["feeToken"] = ftok; res["feeTokenSymbol"] = CUR[fc]["symbol"]
def tr(l):
    if l["topics"][0] != TR or len(l["topics"]) != 3: return None
    return ("0x" + l["topics"][1][-40:], "0x" + l["topics"][2][-40:], q(l["data"]) if l["data"] != "0x" else 0)
sender = tx["from"].lower()
# --- segment the transaction's logs: debit prefix, main call, credit suffix
seq = []
for l in mylogs:
    t = tr(l) if l["address"].lower() == ftok else None
    seq.append({"i": q(l["logIndex"]), "address": l["address"].lower(), "transfer": t, "namesPM": l["address"].lower() == PM or any(PM[2:] in x for x in l["topics"][1:])})
# debit: first log, fee token, from sender. credit: maximal suffix of fee-token transfers whose source equals the debit sink.
d0 = seq[0]["transfer"] if seq else None
chk("debit.isFirstLog", bool(d0) and d0[0] == sender, d0)
sink = d0[1] if d0 else None; debit = d0[2] if d0 else 0
k = len(seq)
while k > 1 and seq[k - 1]["transfer"] and seq[k - 1]["transfer"][0] == sink: k -= 1
credit = seq[k:]; main = seq[1:k]
res["debit"] = {"logIndex": seq[0]["i"], "from": d0[0], "to": d0[1], "amount": debit} if d0 else None
res["credit"] = [{"logIndex": c["i"], "from": c["transfer"][0], "to": c["transfer"][1], "amount": c["transfer"][2]} for c in credit]
res["mainLogs"] = len(main); res["mainLogsNamingPM"] = sum(1 for m in main if m["namesPM"])
csum = sum(c["transfer"][2] for c in credit)
chk("credit.sumEqualsDebit", csum == debit and len(credit) >= 1, {"debit": debit, "creditSum": csum, "n": len(credit)})
chk("credit.refundGoesToSender", any(c["transfer"][1] == sender for c in credit) or res["gasUsed"] == res["gasLimit"])
chk("debitCredit.neverNamePM", all(PM not in (c["transfer"][0], c["transfer"][1]) for c in credit) and PM not in (d0[0], d0[1]))
chk("main.containsEveryPMLog", all(not s["namesPM"] for s in [seq[0]] + credit) and res["mainLogsNamingPM"] >= 1, res["mainLogsNamingPM"])
chk("main.noSinkTransferInside", all(not (m["transfer"] and sink in (m["transfer"][0], m["transfer"][1])) for m in main) if sink != "0x" + "0" * 40 else True)
# fee arithmetic in fee-token units as the logs show them
scale = 10 ** (18 - CUR[fc]["decimals"]) if CUR[fc]["isAdapter"] else 1
price = res["effectiveGasPrice"]; bf = res["receiptBaseFee"] or 0
res["feeMath"] = {"scale": scale, "gasLimit*effectiveGasPrice": res["gasLimit"] * price, "debitExpectedFloor": res["gasLimit"] * price // scale,
                  "baseFeePart=gasUsed*receiptBaseFee/scale": res["gasUsed"] * bf // scale, "tipPart=gasUsed*(effective-baseFee)/scale": res["gasUsed"] * (price - bf) // scale}
chk("debit.equalsGasLimitTimesEffectivePrice", debit in (res["feeMath"]["debitExpectedFloor"], -(-res["gasLimit"] * price // scale)), res["feeMath"])
amts = sorted(c["transfer"][2] for c in credit if c["transfer"][1] != sender)
exp = sorted(x for x in (res["feeMath"]["baseFeePart=gasUsed*receiptBaseFee/scale"], res["feeMath"]["tipPart=gasUsed*(effective-baseFee)/scale"]) if x)
chk("credit.baseAndTipMatchReceipt", all(any(abs(a - e) <= 1 for a in amts) for e in exp) and len(amts) <= 2, {"nonSenderCredits": amts, "expected": exp})
# --- balance slots and proofs
def find_slot(tok, who, blk):
    want = q(rpc(A, "eth_call", [{"to": tok, "data": "0x70a08231" + "0" * 24 + who[2:]}, hex(blk)]))
    cands = list(range(0, 260)) + [0x52c63247e1f47db19d5ce0460030c497f067ca4cebf71ba98eeadabe20bace00]
    if want == 0: return None, want
    for i in cands:
        s = h(keccak(bytes(12) + hx(who) + i.to_bytes(32, "big")))
        v = q(rpc(A, "eth_getStorageAt", [tok, s, hex(blk)]))
        if v == want or (v & ((1 << 255) - 1)) == want and v: return i, want
    return None, want
slotcache = json.load(open("out/slots.json")) if os.path.exists("out/slots.json") else {}
tokens = sorted({ftok} | {l["address"].lower() for l in logs if l["address"].lower() in TOK and tr(l) and PM in tr(l)[:2]})
res["tokens"] = {}
for tok in tokens:
    if tok not in slotcache:
        i, _ = find_slot(tok, PM, N)
        slotcache[tok] = i; json.dump(slotcache, open("out/slots.json", "w"))
    base = slotcache[tok]
    T = res["tokens"][tok] = {"symbol": TOK[tok]["symbol"], "mappingSlot": base if base is None or base < 1000 else hex(base), "accounts": {}}
    if base is None: chk(f"slotFound.{tok}", False); continue
    who = {PM: "PoolManager"}
    if tok == ftok:
        who[sender] = "sender"; who[sink] = "debitSink"
        for c in credit: who.setdefault(c["transfer"][1], "creditRecipient")
    net = {a: 0 for a in who}
    nlogs = {a: 0 for a in who}
    for l in logs:
        if l["address"].lower() != tok: continue
        t = tr(l)
        if not t: continue
        for a in who:
            if t[0] == a: net[a] -= t[2]; nlogs[a] += 1
            if t[1] == a: net[a] += t[2]; nlogs[a] += 1
    for a, role in who.items():
        s = h(keccak(bytes(12) + hx(a) + base.to_bytes(32, "big"))); vals = []
        for n in (N - 1, N):
            pr = rpc(A, "eth_getProof", [tok, [s], hex(n)], tries=12)
            json.dump(pr, open(f"{outdir}/proof-{tok[2:10]}-{a[2:10]}-{n}.json", "w"))
            acct = verify_proof(hx(hd[n]["stateRoot"]), hx(tok), [hx(x) for x in pr["accountProof"]])
            fields, _ = rlp_decode(acct); sroot = fields[2]
            v = verify_proof(sroot, hx(s), [hx(x) for x in pr["storageProof"][0]["proof"]])
            val = int.from_bytes(rlp_decode(v)[0], "big") if v else 0
            vals.append(val & ((1 << 255) - 1))
        d = vals[1] - vals[0]
        T["accounts"][a] = {"role": role, "slot": s, "provenBefore": vals[0], "provenAfter": vals[1], "provenDelta": d, "logNet": net[a], "transferLogs": nlogs[a], "equal": d == net[a]}
        if a == "0x" + "0" * 40: T["accounts"][a]["equal"] = True; continue   # the zero address holds no balance in a burn/mint token
        chk(f"balance.{TOK[tok]['symbol']}.{role}.{a[:10]}", d == net[a], {"provenDelta": d, "logNet": net[a]})
res["clientBefore"] = c0; res["clientAfter"] = rpc(A, "web3_clientVersion", []); res["second"] = {"rpc": B, "client": rpc(B, "web3_clientVersion", [])}
json.dump(res, open(f"{outdir}/reconcile-{txh[:10]}.json", "w"), indent=1)
bad = [k for k, v in res["checks"].items() if not v["pass"]]
print(txh[:12], N, res["feeTokenSymbol"], "ok" if res["ok"] else "FAIL " + ",".join(bad), "| debit", debit, "credit", [c["amount"] for c in res["credit"]], "| main logs", res["mainLogs"], "PM", res["mainLogsNamingPM"],
      "|", {T["symbol"]: {v["role"]: (v["provenDelta"], v["logNet"]) for v in T["accounts"].values()} for T in res["tokens"].values()})
