"""Walk the sync committee handovers from a checkpoint root published in go-ethereum's source to the current period.

  walk.py <work dir> <lc json of run_lc.py> <out json> [<processes>]

Trusted root: beacon/params/checkpoint_mainnet.hex of ethereum/go-ethereum at tags v1.17.0 to v1.17.10 and master
(dl/geth/). The bootstrap at that root gives the committee of its period. For each period p the update of that
period must be attested and signed in p by at least 342 members of committee p, and its next committee, proven by
branch under the attested state root, becomes committee p+1. The last committee must equal the one that
run_lc.py took from the Checkpointz roots.

Each period is one independent job (committee p comes from the update of p-1, whose branch is checked in the job
of p-1), so the jobs run in a process pool.
"""
import sys, os, json, gzip, hashlib, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bls381, ssz, lc

work = sys.argv[1]
def lower(x):
    if isinstance(x, dict): return {k: lower(v) for k, v in x.items()}
    if isinstance(x, list): return [lower(v) for v in x]
    return x.lower() if isinstance(x, str) else x
def load_updates(op):
    d = lower(json.load(gzip.open(os.path.join(work, f"raw/updates-1600-1925-{op}.json.gz"))))
    out = {}
    for x in d: out.setdefault(lc.period_of(x["data"]["attested_header"]["beacon"]["slot"]), x["data"])
    return out

_suite = None; _sched = None; _gvr = None
def job(args):
    global _suite, _sched
    p, committee, u = args
    if _suite is None:
        _suite = bls381.Suite(os.path.join(work, "dl/rfc/rfc9380.txt")); _sched = lc.fork_schedule(os.path.join(work, "dl/specs/configs_mainnet.yaml"))
    validated = {}
    def bls(pks, msg, sig): return bls381.fast_aggregate_verify(_suite, pks, msg, sig, validated)
    t = time.time()
    try:
        r = lc.check_update(u, committee, p, _gvr_value, _sched, bls, require_finality=True, require_next_committee=True)
        r.pop("blsJob"); r["ok"] = True
    except lc.Reject as e: r = {"ok": False, "reject": str(e)}
    r["period"] = p; r["seconds"] = round(time.time() - t, 1); r["committeeRoot"] = "0x" + ssz.htr_sync_committee(committee).hex()
    return r

if __name__ == "__main__":
    lcp, outp = sys.argv[2], sys.argv[3]; procs = int(sys.argv[4]) if len(sys.argv) > 4 else 4
    lcr = json.load(open(lcp)); _gvr_value = lcr["genesisValidatorsRoot"]["value"]
    tags = {}
    for f in sorted(os.listdir(os.path.join(work, "dl/geth"))):
        if f.startswith("checkpoint_mainnet-"): tags[f[len("checkpoint_mainnet-"):-4]] = open(os.path.join(work, "dl/geth", f)).read().strip()
    root = tags["v1.17.10"]
    bs = lower(json.load(open(os.path.join(work, "raw/bootstrap-geth-checkpoint-lodestar.json"))))["data"]
    c0, p0 = lc.check_bootstrap(bs, root)
    upL, upP = load_updates("lodestar"), load_updates("publicnode")
    last = max(upL)
    res = {"trustedRoot": root, "trustedRootSource": "ethereum/go-ethereum beacon/params/checkpoint_mainnet.hex", "tagsWithThisRoot": sorted(t for t, v in tags.items() if v == root),
           "otherTags": {t: v for t, v in tags.items() if v != root}, "bootstrapSlot": int(bs["header"]["beacon"]["slot"]), "firstPeriod": p0, "lastUpdatePeriod": last,
           "operatorsEqual": {"periodsInBoth": 0, "equal": 0, "onlyLodestar": [], "differ": []}}
    for p in range(p0, last + 1):
        if p not in upL: raise SystemExit(f"no update for period {p}")
        if p in upP:
            res["operatorsEqual"]["periodsInBoth"] += 1
            if upP[p] == upL[p]: res["operatorsEqual"]["equal"] += 1
            else: res["operatorsEqual"]["differ"].append(p)
        else: res["operatorsEqual"]["onlyLodestar"].append(p)
    committees = {p0: c0}
    for p in range(p0, last + 1): committees[p + 1] = upL[p]["next_sync_committee"]
    _gvr = _gvr_value
    def init(g):
        global _gvr_value
        _gvr_value = g
    t0 = time.time()
    with Pool(procs, initializer=init, initargs=(_gvr_value,)) as pool:
        rows = pool.map(job, [(p, committees[p], upL[p]) for p in range(p0, last + 1)], chunksize=1)
    res["periods"] = rows
    res["allOk"] = all(r["ok"] for r in rows)
    ok = [r for r in rows if r["ok"]]
    res["minParticipants"] = min(r["participants"] for r in ok) if ok else None
    res["forkVersionsUsed"] = {}
    for r in ok: res["forkVersionsUsed"].setdefault(r["forkVersion"], [r["period"], r["period"]])[1] = r["period"]
    want1 = [s for s in lcr["steps"] if s["step"].startswith("bootstrap at T1")][0]["committeeRoot"]
    want0 = [s for s in lcr["steps"] if s["step"].startswith("bootstrap at T0")][0]["committeeRoot"]
    res["committeeOfCurrentPeriod"] = "0x" + ssz.htr_sync_committee(committees[last]).hex()
    res["equalsCommitteeFromCheckpointzRootT1"] = res["committeeOfCurrentPeriod"] == want1
    res["equalsCommitteeFromCheckpointzRootT0"] = "0x" + ssz.htr_sync_committee(committees[last - 1]).hex() == want0
    res["handovers"] = last - p0
    res["seconds"] = round(time.time() - t0)
    res["ok"] = res["allOk"] and res["equalsCommitteeFromCheckpointzRootT1"] and res["equalsCommitteeFromCheckpointzRootT0"]
    json.dump(res, open(outp, "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "periods"}, indent=1)); print([r for r in rows if not r["ok"]][:5])
    sys.exit(0 if res["ok"] else 1)
