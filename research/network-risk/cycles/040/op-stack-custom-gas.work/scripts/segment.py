"""For every type 0x7b transaction listed in out/cip64-pm-txs.json: bind the receipts of its block to the header
(header hash recomputed, receipts root recomputed, two providers), split the transaction's logs into debit, main call
and credit, and check the fee arithmetic against the receipt. Works on any block, inside or outside the proof window.
Also exposes seg() for reuse. Usage: segment.py <out.json> [txhash ...]"""
import sys, json, os; sys.path.insert(0, "scripts")
from lib import *
A = "https://forno.celo.org"; B = os.environ.get("SECOND", "https://rpc.ankr.com/celo")
PM = "0x288dc841a52fca2707c6947b3a777c5e56cd87bc"; ZERO = "0x" + "0" * 40
TR = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
fcd = json.load(open("out/fcd.json")); CUR = {r["feeCurrency"]: r for r in fcd["currencies"]}
def enc_receipt(r):
    logs = [[hx(l["address"]), [hx(t) for t in l["topics"]], hx(l["data"])] for l in r["logs"]]
    f = [q(r["status"]), q(r["cumulativeGasUsed"]), hx(r["logsBloom"]), logs]; t = q(r["type"])
    if t == 0x7e:
        if r.get("depositNonce") is not None: f.append(q(r["depositNonce"]))
        if r.get("depositReceiptVersion") is not None: f.append(q(r["depositReceiptVersion"]))
    if t == 0x7b and r.get("baseFee") is not None: f.append(q(r["baseFee"]))
    body = rlp(f); return body if t == 0 else bytes([t]) + body
def tr(l):
    if not l["topics"] or l["topics"][0] != TR or len(l["topics"]) != 3: return None
    return ("0x" + l["topics"][1][-40:], "0x" + l["topics"][2][-40:], q(l["data"]) if l["data"] != "0x" else 0)
def seg(tx, me, coinbase):
    """tx: transaction JSON, me: its receipt. Returns dict with debit, credit, main, checks."""
    out = {"checks": {}}
    def chk(n, c, d=None): out["checks"][n] = {"pass": bool(c), "detail": d}
    fc = tx["feeCurrency"].lower(); ftok = CUR[fc]["token"]; sender = tx["from"].lower(); logs = me["logs"]
    seq = [{"i": q(l["logIndex"]), "address": l["address"].lower(), "t": tr(l) if l["address"].lower() == ftok else None,
            "namesPM": l["address"].lower() == PM or any(PM[2:] in x for x in l["topics"][1:])} for l in logs]
    d0 = seq[0]["t"] if seq else None
    chk("debit.isFirstLog", bool(d0) and d0[0] == sender, d0)
    if not d0: return out
    sink, debit = d0[1], d0[2]
    k = len(seq); seen_sink = False
    while k > 1 and seq[k - 1]["t"]:
        f, t, a = seq[k - 1]["t"]
        if f == sink: seen_sink = True; k -= 1; continue
        if f == sender and t != sender and not seen_sink and sink == ZERO: k -= 1; continue   # mint to sender, then sender pays tip and base fee
        break
    # for burn/mint tokens the suffix is [mint sink->sender, sender->recipient...]; stop extending left of the mint
    credit = seq[k:]; main = seq[1:k]
    gl, gu, price = q(tx["gas"]), q(me["gasUsed"]), q(me["effectiveGasPrice"]); bf = q(me["baseFee"]) if me.get("baseFee") else 0
    scale = 10 ** (18 - CUR[fc]["decimals"]) if CUR[fc]["isAdapter"] else 1
    from_sink = sum(c["t"][2] for c in credit if c["t"][0] == sink)
    to_others = sum(c["t"][2] for c in credit if c["t"][1] != sender)
    to_sender = sum(c["t"][2] for c in credit if c["t"][1] == sender) - sum(c["t"][2] for c in credit if c["t"][0] == sender)
    out.update(feeToken=ftok, symbol=CUR[fc]["symbol"], sink=sink, debit=debit, debitLog=seq[0]["i"],
               credit=[{"i": c["i"], "from": c["t"][0], "to": c["t"][1], "amount": c["t"][2]} for c in credit],
               mainFirst=main[0]["i"] if main else None, mainLast=main[-1]["i"] if main else None, mainLogs=len(main),
               mainLogsNamingPM=sum(1 for m in main if m["namesPM"]), gasLimit=gl, gasUsed=gu, effectiveGasPrice=price, receiptBaseFee=bf, scale=scale,
               senderNetOfDebitAndCredit=to_sender - debit)
    chk("debit.equalsGasLimitTimesEffectivePrice", debit in (gl * price // scale, -(-gl * price // scale)), {"debit": debit, "expected": gl * price // scale})
    chk("credit.present", len(credit) >= 1 and from_sink > 0 or debit == 0, len(credit))
    chk("credit.fromSinkEqualsDebit", from_sink == debit, {"fromSink": from_sink, "debit": debit})
    tip = gu * (price - bf) // scale; refund = (gl - gu) * price // scale
    chk("credit.senderKeepsRefund", to_sender - 0 in (refund, refund + 1) , {"toSenderNet": to_sender, "refundExpected": refund})
    chk("credit.othersGetUsedFee", to_others == debit - to_sender and abs(to_others - gu * price // scale) <= 2, {"toOthers": to_others, "used": gu * price // scale, "tipExpected": tip})
    HANDLER = "0xcd437749e43a154c07f3553504c68fbfd56b8778"
    to_vault = sum(c["t"][2] for c in credit if c["t"][1] == coinbase.lower()); to_handler = sum(c["t"][2] for c in credit if c["t"][1] == HANDLER)
    base_exp = gu * bf if scale == 1 else debit - refund - tip
    chk("credit.tipAndBaseSplit", to_vault == tip and to_handler == base_exp, {"toVault": to_vault, "tipExpected": tip, "toHandler": to_handler, "baseExpected": base_exp})
    chk("credit.recipientsAreVaultAndHandler", all(c["t"][1] in (sender, coinbase.lower(), "0xcd437749e43a154c07f3553504c68fbfd56b8778") for c in credit), sorted({c["t"][1] for c in credit}))
    chk("debitCredit.neverNamePM", PM not in (d0[0], d0[1]) and all(PM not in (c["t"][0], c["t"][1]) for c in credit))
    chk("main.holdsEveryLogNamingPM", not seq[0]["namesPM"] and all(not c["namesPM"] for c in credit) and out["mainLogsNamingPM"] >= 1, out["mainLogsNamingPM"])
    chk("main.noTransferFromSink", all(not (m["t"] and m["t"][0] == sink) for m in main) if sink != ZERO else all(not (m["t"] and m["t"][0] == ZERO and m["t"][1] == sender and m["t"][2] == debit) for m in main))
    out["ok"] = all(c["pass"] for c in out["checks"].values())
    return out
def block_bind(N):
    """Header and receipts of block N bound together; returns (header, receipts, checks)."""
    c = {}
    a = rpc(A, "eth_getBlockByNumber", [hex(N), False], accept_null=False); b = rpc(B, "eth_getBlockByNumber", [hex(N), False], accept_null=False)
    c["header.hashRecomputed"] = h(header_hash(a)) == a["hash"]
    c["header.secondProviderSame"] = b["hash"] == a["hash"] and h(header_hash(b)) == b["hash"]
    rc = None
    for u in (A, B):
        try: rc = rpc(u, "eth_getBlockReceipts", [hex(N)], accept_null=False, tries=5); src = u; break
        except Exception as e: continue
    c["receipts.source"] = src
    c["receiptsRoot.recomputed"] = h(index_trie_root([enc_receipt(r) for r in rc])) == a["receiptsRoot"]
    return a, rc, c
if __name__ == "__main__":
    outp = sys.argv[1]; want = set(sys.argv[2:])
    rows = json.load(open("out/cip64-pm-txs.json")); res = {"endpointA": A, "endpointB": B, "clientA": rpc(A, "web3_clientVersion", []), "clientB": rpc(B, "web3_clientVersion", []), "txs": []}
    os.makedirs("raw/receipts", exist_ok=True)
    for r in rows:
        if want and r["tx"] not in want: continue
        hd, rc, c = block_bind(r["block"])
        json.dump({"header": hd, "receipts": rc}, open(f"raw/receipts/block-{r['block']}.json", "w"))
        me = next(x for x in rc if x["transactionHash"] == r["tx"])
        tx = rpc(B, "eth_getTransactionByHash", [r["tx"]], accept_null=False)
        s = seg(tx, me, hd["miner"]); s.update(tx=r["tx"], block=r["block"], blockHash=hd["hash"], status=me["status"], bind=c, sender=tx["from"], to=tx["to"])
        s["ok"] = s.get("ok", False) and all(v for k, v in c.items() if k != "receipts.source")
        res["txs"].append(s)
        bad = [k for k, v in s["checks"].items() if not v["pass"]] + [k for k, v in c.items() if v is False]
        print(r["block"], r["tx"][:12], s.get("symbol"), "ok" if s["ok"] else "FAIL " + ",".join(bad), "debit@", s.get("debitLog"), "main", s.get("mainFirst"), "-", s.get("mainLast"), "credit@", [x["i"] for x in s.get("credit", [])], "status", me["status"])
    res["all"] = len(res["txs"]); res["okCount"] = sum(1 for t in res["txs"] if t["ok"])
    json.dump(res, open(outp, "w"), indent=1); print(res["okCount"], "of", res["all"], "ok")
