"""R1 (receipt structure) and R2 (balances by proof) for Celo fee currency transactions that reach the PoolManager.

Usage: r12.py <out.json> <block> [<block> ...]
Providers: headers and proofs from celo.drpc.org, receipts from celo-rpc.publicnode.com (fallback rpc.ankr.com/celo),
header hash also read from forno.celo.org only as a third voice. No file of tools/opdiff is imported.
"""
import sys, json
import vlib as v
PM = "0x288dc841a52fca2707c6947b3a777c5e56cd87bc"
PMT = v.addr_topic(PM)
H1, RC, RC2, H3 = "https://celo.drpc.org", "https://celo-rpc.publicnode.com", "https://rpc.ankr.com/celo", "https://forno.celo.org"
CELO = "0x471ece3750da237f93b8e339c536989b8978a438"
NS = 0x52c63247e1f47db19d5ce0460030c497f067ca4cebf71ba98eeadabe20bace00
MASK = (1 << 255) - 1

def hdr(url, bn):
    h = v.rpc(url, "eth_getBlockByNumber", [hex(bn), False])
    return h

def is_transfer(l): return l["topics"] and l["topics"][0] == v.TRANSFER and len(l["topics"]) == 3
def val(l): return int(l["data"], 16) if l["data"] != "0x" else 0
def taddr(t): return "0x" + t[-40:]

_slotcache = {}
def find_slot(token, holder, bn):
    """Find the mapping base slot s with word at keccak(pad(holder) ++ pad(s)) equal to balanceOf(holder) at block bn."""
    bal = int(v.rpc(H1, "eth_call", [{"to": token, "data": "0x70a08231" + "00" * 12 + holder[2:]}, hex(bn)]), 16)
    cands = ([_slotcache[token]] if token in _slotcache else []) + list(range(0, 260)) + [NS, NS + 1]
    for s in cands:
        key = v.k(bytes(12) + v.hx(holder) + s.to_bytes(32, "big"))
        w = int(v.rpc(H1, "eth_getStorageAt", [token, "0x" + key.hex(), hex(bn)]), 16)
        if bal != 0 and (w == bal or (w & MASK) == bal):
            _slotcache[token] = s
            return s, key, bal
    return None, None, bal

def proven_word(token, key, h):
    p = v.rpc(H1, "eth_getProof", [token, ["0x" + key.hex()], h["number"]])
    acct = v.prove_account(v.hx(h["stateRoot"]), v.hx(token), p["accountProof"])
    return v.prove_slot(acct["storageRoot"], key, p["storageProof"][0]["proof"])

def proven_native(addr, h):
    p = v.rpc(H1, "eth_getProof", [addr, [], h["number"]])
    acct = v.prove_account(v.hx(h["stateRoot"]), v.hx(addr), p["accountProof"])
    return acct["balance"] if acct else 0

def do_block(bn):
    out = {"block": bn}
    hN, hP = hdr(H1, bn), hdr(H1, bn - 1)
    out["hash"] = hN["hash"]; out["stateRoot"] = hN["stateRoot"]; out["receiptsRoot"] = hN["receiptsRoot"]
    out["headerHashOk"] = v.header_hash(hN).hex() == hN["hash"][2:] and v.header_hash(hP).hex() == hP["hash"][2:] and hN["parentHash"] == hP["hash"]
    others = {}
    for u in (RC, RC2, H3):
        try: others[u] = v.rpc(u, "eth_getBlockByNumber", [hex(bn), False], tries=2)["hash"]
        except Exception as e: others[u] = "ERR " + str(e)[:80]
    out["hashOtherProviders"] = others
    out["hashAgrees"] = sum(1 for x in others.values() if x == hN["hash"])
    try: rc = v.rpc(RC, "eth_getBlockReceipts", [hex(bn)], tries=2); out["receiptsFrom"] = RC
    except Exception: rc = v.rpc(RC2, "eth_getBlockReceipts", [hex(bn)]); out["receiptsFrom"] = RC2
    out["receiptsRootOk"] = v.receipts_root(rc).hex() == hN["receiptsRoot"][2:]
    out["receiptsRootOkWithoutBaseFeeField"] = v.receipts_root(rc, "plain").hex() == hN["receiptsRoot"][2:]
    coinbase = hN["miner"].lower()
    # ---------------- R1
    txs = []
    for r in rc:
        logs = r["logs"]
        touches = any(l["address"].lower() == PM or (is_transfer(l) and PMT in l["topics"][1:]) for l in logs)
        if r["type"] != "0x7b" or not touches: continue
        t = {"tx": r["transactionHash"], "from": r["from"], "status": r["status"], "nLogs": len(logs)}
        first = logs[0]
        tok = first["address"].lower(); t["feeToken"] = tok
        sender_t = v.addr_topic(r["from"])
        t["debitIsFirst"] = is_transfer(first) and first["topics"][1] == sender_t
        sink_t = first["topics"][2] if is_transfer(first) else None
        t["debitSink"] = taddr(sink_t) if sink_t else None
        t["debit"] = val(first)
        # Two shapes are accepted, both read from the logs alone.
        #  A (sink): debit Transfer(sender -> sink); credits are the trailing run of Transfer(sink -> x).
        #  B (burn and mint): debit Transfer(sender -> 0); credits are Transfer(0 -> sender, debit amount)
        #    followed by Transfer(sender -> fee recipient) and Transfer(sender -> fee handler) as the last logs.
        zero_t = "0x" + "00" * 32
        j = len(logs)
        if sink_t != zero_t:
            t["shape"] = "A sink"
            while j > 1 and is_transfer(logs[j - 1]) and logs[j - 1]["address"].lower() == tok and logs[j - 1]["topics"][1] == sink_t: j -= 1
            credits = logs[j:]
            t["conserved"] = sum(val(l) for l in credits) == t["debit"]
            t["creditToSender"] = any(l["topics"][2] == sender_t for l in credits)
        else:
            # burn and mint tokens. Two layouts of the credit are accepted:
            #  B: mint(0 -> sender, debit amount), then Transfer(sender -> fee recipient), Transfer(sender -> fee handler)
            #  C: mint(0 -> sender, refund), mint(0 -> fee recipient, tip), mint(0 -> fee handler, base fee), summing to the debit
            def ft(l): return is_transfer(l) and l["address"].lower() == tok
            if ft(logs[-1]) and logs[-1]["topics"][1] == sender_t:
                t["shape"] = "B burn, mint to sender, sender pays"
                while j > 1 and ft(logs[j - 1]) and logs[j - 1]["topics"][1] == sender_t: j -= 1
                if j > 1 and ft(logs[j - 1]) and logs[j - 1]["topics"][1] == zero_t and logs[j - 1]["topics"][2] == sender_t:
                    j -= 1
                    credits = logs[j:]
                    t["conserved"] = val(credits[0]) == t["debit"] and sum(val(l) for l in credits[1:]) <= t["debit"]
                    t["creditToSender"] = True
                else:
                    credits = []; j = len(logs); t["conserved"] = False; t["creditToSender"] = False
            else:
                t["shape"] = "C burn, three mints"
                acc = 0
                while j > 1 and ft(logs[j - 1]) and logs[j - 1]["topics"][1] == zero_t and acc < t["debit"]:
                    acc += val(logs[j - 1]); j -= 1
                credits = logs[j:]
                t["conserved"] = acc == t["debit"]
                t["creditToSender"] = any(l["topics"][2] == sender_t for l in credits)
        t["nCredits"] = len(credits)
        t["creditTo"] = [taddr(l["topics"][2]) for l in credits]
        t["credits"] = [val(l) for l in credits]
        t["creditToCoinbase"] = any(taddr(l["topics"][2]) == coinbase for l in credits)
        t["creditsOnlyToSenderCoinbaseHandler"] = all(taddr(l["topics"][2]) in (r["from"].lower(), coinbase, "0xcd437749e43a154c07f3553504c68fbfd56b8778") for l in credits)
        t["feeEndsNamePM"] = any(PMT in l["topics"][1:] for l in [first] + credits)
        mid = logs[1:j]
        pm_idx = [i + 1 for i, l in enumerate(mid) if l["address"].lower() == PM or (is_transfer(l) and PMT in l["topics"][1:])]
        t["pmLogPositions"] = [min(pm_idx), max(pm_idx)] if pm_idx else None
        t["pmStrictlyInside"] = bool(pm_idx) and min(pm_idx) >= 1 and max(pm_idx) < j
        t["pmMovedFeeToken"] = any(is_transfer(l) and l["address"].lower() == tok and PMT in l["topics"][1:] for l in mid)
        # any further transfer in the fee token to or from the sink inside the main call would be a debit or credit in the middle
        t["sinkTransfersInside"] = sum(1 for l in mid if is_transfer(l) and l["address"].lower() == tok and sink_t in l["topics"][1:])
        # a debit taken from the PoolManager, or a credit paid to it, inside the main call would be a fee token transfer
        # between the PoolManager and the sink (or a burn from it or a mint to it for the burn and mint shape)
        t["pmToSinkInside"] = sum(1 for l in mid if is_transfer(l) and l["address"].lower() == tok and l["topics"][1] == PMT and l["topics"][2] == sink_t)
        t["sinkToPmInside"] = sum(1 for l in mid if is_transfer(l) and l["address"].lower() == tok and l["topics"][1] == sink_t and l["topics"][2] == PMT)
        tx = v.rpc(RC2, "eth_getTransactionByHash", [r["transactionHash"]])
        t["feeCurrencyField"] = tx.get("feeCurrency"); t["baseFee"] = r.get("baseFee"); t["gasUsed"] = int(r["gasUsed"], 16)
        t["ok"] = bool(t["debitIsFirst"] and t["nCredits"] >= 2 and t["conserved"] and t["creditToSender"] and not t["feeEndsNamePM"] and t["pmStrictlyInside"]
                       and t["pmToSinkInside"] == 0 and t["sinkToPmInside"] == 0 and (t["shape"] != "A sink" or t["sinkTransfersInside"] == 0) and t["creditsOnlyToSenderCoinbaseHandler"])
        txs.append(t)
    out["feeTxs"] = txs
    # ---------------- R2
    sums = {}
    for r in rc:
        for l in r["logs"]:
            if not is_transfer(l): continue
            tok = l["address"].lower()
            for who, sign in ((l["topics"][1], -1), (l["topics"][2], +1)):
                sums.setdefault(tok, {}).setdefault(taddr(who), 0)
                sums[tok][taddr(who)] += sign * val(l)
    checks = []
    want = []
    for tok, m in sums.items():
        if PM in m: want.append((tok, PM))
    for t in txs:
        tok = t["feeToken"]
        for a in [t["from"].lower(), t["debitSink"]] + t["creditTo"]:
            if (tok, a) not in want and a != "0x" + "00" * 20: want.append((tok, a))
        if (tok, PM) not in want: want.append((tok, PM))
    import os
    if os.environ.get("R2", "1") == "0": want = []
    for tok, a in want:
        c = {"token": tok, "holder": a, "logSum": sums.get(tok, {}).get(a, 0)}
        try:
            if tok == CELO:
                b0, b1 = proven_native(a, hP), proven_native(a, hN)
                c.update({"kind": "native balance by account proof", "before": str(b0), "after": str(b1), "delta": b1 - b0})
                c["equal"] = (b1 - b0) == c["logSum"]
                c["note"] = "native value moves carry no Transfer log, so equality is not expected for this token"
            else:
                s, key, bal = find_slot(tok, a, bn)
                if s is None:
                    s, key, bal0 = find_slot(tok, a, bn - 1)
                if s is None:
                    c.update({"kind": "slot not found", "equal": None, "balanceOfAtN": str(bal)})
                else:
                    w0, w1 = proven_word(tok, key, hP), proven_word(tok, key, hN)
                    c.update({"kind": "storage word by proof", "mappingSlot": hex(s), "key": "0x" + key.hex(), "before": str(w0 & MASK), "after": str(w1 & MASK), "delta": (w1 & MASK) - (w0 & MASK)})
                    c["equal"] = c["delta"] == c["logSum"]
        except Exception as e:
            c.update({"kind": "error", "equal": None, "error": str(e)[:200]})
        checks.append(c)
    out["balanceChecks"] = checks
    return out

if __name__ == "__main__":
    outp = sys.argv[1]; res = {"builds": {}}
    for u in (H1, RC, RC2, H3):
        try: res["builds"][u] = v.rpc(u, "web3_clientVersion", [], tries=2)
        except Exception as e: res["builds"][u] = "ERR"
    res["blocks"] = []
    for b in sys.argv[2:]:
        r = do_block(int(b)); res["blocks"].append(r)
        print(b, "hdr", r["headerHashOk"], "agree", r["hashAgrees"], "rroot", r["receiptsRootOk"], "plain", r["receiptsRootOkWithoutBaseFeeField"], "feeTxs", [(t["tx"][:10], t["ok"], t["nCredits"], t["pmMovedFeeToken"]) for t in r["feeTxs"]], flush=True)
        for c in r["balanceChecks"]: print("   ", c["token"][:10], c["holder"][:10], c["kind"], c.get("delta"), c["logSum"], c["equal"], c.get("error", ""), flush=True)
    json.dump(res, open(outp, "w"), indent=1)
