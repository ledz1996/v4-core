"""Second method, sharing no code or node with reconcile.py: the call tree that the Celo Blockscout explorer serves for a
mined transaction (its own node's callTracer). For each type 0x7b transaction that touched the PoolManager:
  T1  no frame of the main call is debitGasFees or creditGasFees (they are not frames of the user's call tree);
  T2  for every sync(X) .. settle()/settleFor() pair of the PoolManager: the balanceOf(PoolManager) the PoolManager read at
      sync (R0) and at settle (R1), the value settle returned (paid), and every state-changing call to X (or to the token X
      adapts) between the two. Expect paid == R1 - R0 == sum of transfer amounts to the PoolManager inside the pair,
      and no other call to X inside the pair;
  T3  every balanceOf read of a fee token by the PoolManager, in order, so the first can be compared with the proven
      balance before the block and the last with the proven balance after it.
Usage: tracecheck.py <out.json>"""
import sys, json, os, time, urllib.request; sys.path.insert(0, "scripts")
from lib import *
PM = "0x288dc841a52fca2707c6947b3a777c5e56cd87bc"
SEL = {"0x58cf9672": "debitGasFees", "0x6a30b253": "creditGasFees", "0x2e0f98ad": "creditGasFees[]", "0xa5841194": "sync", "0x11da60b4": "settle", "0x3dd45adb": "settleFor",
       "0x0b0d9c09": "take", "0x70a08231": "balanceOf", "0xa9059cbb": "transfer", "0x23b872dd": "transferFrom", "0x80f0b44c": "clear", "0x48c89491": "unlock",
       "0xf3cd914c": "swap", "0x156e29f6": "mint6909", "0xf5298aca": "burn6909", "0x5a6bcfda": "modifyLiquidity", "0x234266d7": "donate"}
fcd = json.load(open("out/fcd.json")); TOK = {r["token"]: r for r in fcd["currencies"]}; CUR = {r["feeCurrency"]: r for r in fcd["currencies"]}
def fetch(tx):
    f = f"raw/blockscout/{tx[:10]}-raw-trace.json"
    if os.path.exists(f) and os.path.getsize(f) > 50: return json.load(open(f))
    for t in range(5):
        try:
            req = urllib.request.Request(f"https://celo.blockscout.com/api/v2/transactions/{tx}/raw-trace", headers={"user-agent": "curl/8"})
            d = json.load(urllib.request.urlopen(req, timeout=60, context=CTX)); json.dump(d, open(f, "w")); return d
        except Exception as e: time.sleep(2 + 2 * t); err = e
    raise RuntimeError(str(err))
def flat(n, depth=0, out=None):
    if out is None: out = []
    me = {"depth": depth, "type": n.get("type"), "from": (n.get("from") or "").lower(), "to": (n.get("to") or "").lower(), "sel": (n.get("input") or "0x")[:10],
          "input": n.get("input") or "0x", "output": n.get("output") or "0x", "error": n.get("error"), "start": len(out)}
    out.append(me)
    for c in n.get("calls") or []: flat(c, depth + 1, out)
    me["end"] = len(out); return out
def analyse(tx, feeCurrency):
    d = fetch(tx); root = d[0] if isinstance(d, list) else d
    if "result" in root and "calls" not in root: root = root["result"]
    ev = flat(root); r = {"tx": tx, "frames": len(ev), "rootTo": ev[0]["to"], "rootSel": ev[0]["sel"]}
    ftok = CUR[feeCurrency]["token"]
    r["T1.feeFramesInsideMain"] = sum(1 for e in ev if e["sel"] in ("0x58cf9672", "0x6a30b253", "0x2e0f98ad"))
    r["T1.callsToFeeCurrencyOrTokenFromZero"] = sum(1 for e in ev if e["from"] == "0x" + "0" * 40)
    r["pmCalls"] = [SEL.get(e["sel"], e["sel"]) for e in ev if e["to"] == PM and e["type"] == "CALL"]
    # reads of balances by the PoolManager
    reads = []
    for e in ev:
        if e["from"] == PM and e["sel"] == "0x70a08231" and e["type"] == "STATICCALL" and e["input"][-40:] == PM[2:]:
            reads.append({"at": e["start"], "token": e["to"], "value": int(e["output"], 16) if len(e["output"]) > 2 else None})
    r["T3.pmBalanceReads"] = reads
    # sync .. settle pairs
    pairs = []; open_sync = None
    for e in ev:
        if e["to"] == PM and e["type"] == "CALL" and not e["error"]:
            if e["sel"] == "0xa5841194":
                cur = "0x" + e["input"][-40:]
                rd = [x for x in reads if e["start"] < x["at"] < e["end"]]
                open_sync = {"currency": cur, "syncAt": e["start"], "syncEnd": e["end"], "R0": rd[0]["value"] if rd else None}
            elif e["sel"] in ("0x11da60b4", "0x3dd45adb") and open_sync:
                rd = [x for x in reads if e["start"] < x["at"] < e["end"]]
                p = dict(open_sync); p.update(settleAt=e["start"], R1=rd[0]["value"] if rd else None, paid=int(e["output"], 16) if len(e["output"]) > 2 else None)
                cur = p["currency"]; inside = [x for x in ev if p["syncEnd"] <= x["start"] < p["settleAt"] and x["to"] == cur and x["type"] in ("CALL",) ]
                amt = 0; other = []
                for x in inside:
                    if x["sel"] == "0xa9059cbb" and x["input"][10 + 24:10 + 64] == PM[2:]: amt += int(x["input"][74:138], 16)
                    elif x["sel"] == "0x23b872dd" and x["input"][10 + 64 + 24:10 + 128] == PM[2:]: amt += int(x["input"][138:202], 16)
                    else: other.append(SEL.get(x["sel"], x["sel"]))
                p["callsToCurrencyInside"] = len(inside); p["transfersToPM"] = amt; p["otherStateCallsToCurrency"] = other
                p["isFeeToken"] = cur == ftok
                p["ok"] = (p["R0"] is not None and p["R1"] is not None and p["paid"] == p["R1"] - p["R0"] == amt and not other) if cur != "0x" + "0" * 40 else None
                pairs.append(p); open_sync = None
    r["T2.pairs"] = pairs
    r["T2.feeTokenPairs"] = sum(1 for p in pairs if p["isFeeToken"])
    r["ok"] = r["T1.feeFramesInsideMain"] == 0 and r["T1.callsToFeeCurrencyOrTokenFromZero"] == 0 and all(p["ok"] in (True, None) for p in pairs)
    return r
if __name__ == "__main__":
    rows = json.load(open("out/cip64-pm-txs.json")); out = {"source": "https://celo.blockscout.com/api/v2/transactions/<hash>/raw-trace", "txs": []}
    for row in rows:
        try: a = analyse(row["tx"], row["feeCurrency"])
        except Exception as e: a = {"tx": row["tx"], "error": str(e)[:200], "ok": None}
        a["block"] = row["block"]; a["symbol"] = row["symbol"]; out["txs"].append(a)
        print(row["block"], row["tx"][:12], row["symbol"], a.get("ok"), "frames", a.get("frames"), "feeFrames", a.get("T1.feeFramesInsideMain"), "pairs", [(TOK.get(p["currency"], {}).get("symbol", p["currency"][:8]), p["ok"], p["isFeeToken"]) for p in a.get("T2.pairs", [])], a.get("error", ""))
    out["traced"] = sum(1 for t in out["txs"] if t["ok"] is not None); out["ok"] = sum(1 for t in out["txs"] if t["ok"]); out["feeTokenPairs"] = sum(t.get("T2.feeTokenPairs", 0) for t in out["txs"])
    json.dump(out, open(sys.argv[1], "w"), indent=1); print(out["ok"], "of", out["traced"], "traced ok;", out["feeTokenPairs"], "sync/settle pairs on the fee token")
