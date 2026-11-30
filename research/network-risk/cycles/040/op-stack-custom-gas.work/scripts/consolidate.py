"""Join the results: for every fee currency transaction, the block hash used by segment.py and reconcile.py must equal the
hash reached by the parent walk of l1tie.py from a block whose output root is the rootClaim of a game on Ethereum.
Writes out/summary.json."""
import json, glob, collections
rows = json.load(open("out/cip64-pm-txs.json"))
seg = {t["tx"]: t for t in json.load(open("out/segment.json"))["txs"]}
tr = {t["tx"]: t for t in json.load(open("out/tracecheck.json"))["txs"]}
tc = {}
for f in glob.glob("out/twoclients2*.json"):
    for t in json.load(open(f))["txs"]: tc[t["tx"]] = t
ties = {}
for f in sorted(glob.glob("out/l1tie-celo-part*.json")):
    for t in json.load(open(f))["ties"]:
        if t.get("ok"): ties[t["target"]] = t
rec = {}
for f in glob.glob("raw/recon/reconcile-*.json"):
    r = json.load(open(f)); rec[r["tx"]] = r
out = {"txs": [], "counts": collections.Counter()}
for r in rows:
    s = seg.get(r["tx"]); t = tr.get(r["tx"]); c = tc.get(r["tx"]); tie = ties.get(r["block"]); rc = rec.get(r["tx"])
    row = {"tx": r["tx"], "block": r["block"], "symbol": r["symbol"], "feeTokenMovedByPM": r["feeTokenMovedByPM"],
           "segmentOk": bool(s and s["ok"]), "traceOk": bool(t and t["ok"]), "feeTokenPairs": t.get("T2.feeTokenPairs", 0) if t else 0, "pairs": len(t.get("T2.pairs", [])) if t else 0,
           "twoClientsAgree": c.get("agree") if c else None,
           "tiedToL1": bool(tie and tie["targetHeaders"].get(str(r["block"]), tie["targetHeaders"].get(r["block"], {})).get("hash") == s["blockHash"]) if s and tie else False,
           "game": tie["game"]["proxy"] if tie else None, "gameStatus": tie["status"] if tie else None, "headersWalked": tie["headersWalked"] if tie else None,
           "proofReconciled": rc["ok"] if rc else None}
    if rc and tie:
        th = tie["targetHeaders"]; g = lambda n: th.get(str(n), th.get(n, {}))
        row["proofRootsTiedToL1"] = g(r["block"]).get("stateRoot") == rc["stateRoot"] and g(r["block"] - 1).get("stateRoot") == rc["parentStateRoot"]
    out["txs"].append(row)
    for k in ("segmentOk", "traceOk", "tiedToL1"): out["counts"][k] += bool(row[k])
    out["counts"]["twoClientsAgree"] += bool(row["twoClientsAgree"]); out["counts"]["proofReconciled"] += bool(row["proofReconciled"]); out["counts"]["proofRootsTiedToL1"] += bool(row.get("proofRootsTiedToL1"))
    out["counts"]["gameDefenderWins"] += row["gameStatus"] == 2
out["counts"]["txs"] = len(rows); out["counts"]["feeTokenMovedByPM"] = sum(1 for r in rows if r["feeTokenMovedByPM"])
out["counts"]["syncSettlePairs"] = sum(x["pairs"] for x in out["txs"]); out["counts"]["syncSettlePairsOnFeeToken"] = sum(x["feeTokenPairs"] for x in out["txs"])
out["counts"]["headersWalked"] = sum(t["headersWalked"] for t in ties.values()); out["counts"]["distinctGames"] = len({t["game"]["proxy"] for t in ties.values()})
out["counts"] = dict(out["counts"]); out["bySymbol"] = dict(collections.Counter(r["symbol"] for r in rows))
json.dump(out, open("out/summary.json", "w"), indent=1); print(json.dumps(out["counts"], indent=1)); print(out["bySymbol"])
bad = [x for x in out["txs"] if not (x["segmentOk"] and x["traceOk"] and x["tiedToL1"] and x["twoClientsAgree"])]
print("incomplete:", [(x["block"], x["tx"][:10], x["segmentOk"], x["traceOk"], x["tiedToL1"], x["twoClientsAgree"]) for x in bad])
