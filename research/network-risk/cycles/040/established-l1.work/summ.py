"""Run verify.py over capture files and write one result line per file to out/verify_<chain>.jsonl; print a short summary."""
import json, sys, glob, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify
def main(cid, only_new=True):
    outp = f"out/verify_{cid}.jsonl"; done = {}
    if os.path.exists(outp):
        for l in open(outp):
            d = json.loads(l); done[d["file"]] = d
    for p in sorted(glob.glob(f"raw/{cid}/*.json")):
        if p in done and only_new: continue
        try: done[p] = verify.verify(p)
        except Exception as e: done[p] = {"file": p, "chainId": cid, "ok": False, "crash": repr(e)[:300]}
    with open(outp, "w") as f:
        for p in sorted(done): f.write(json.dumps(done[p]) + "\n")
    res = list(done.values()); ok = [r for r in res if r.get("ok")]
    kinds = {}; ntx = 0; nstate = 0
    for r in ok:
        for t in r["txs"]:
            ntx += 1
            if t["changed"]: nstate += 1
            for k in t["kinds"]: kinds[k] = kinds.get(k, 0) + 1
    print(f"chain {cid}: {len(res)} transitions, {len(ok)} close; {ntx} PoolManager transactions replayed, {nstate} of them changed storage")
    print("  not ok:", [(r["file"], r.get("fail") or r.get("incomplete") or r.get("crash")) for r in res if not r.get("ok")][:8])
    print("  receipts root ok:", sum(1 for r in ok if r.get("receiptsRootOk")), "header hash recomputed:", sum(1 for r in ok if all(r["headerHashRecomputed"])))
    print("  kinds:", json.dumps(dict(sorted(kinds.items()))))
if __name__ == "__main__":
    for c in sys.argv[1:]: main(int(c.lstrip("+")), not c.startswith("+"))
