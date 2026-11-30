"""Writes MANIFEST.json: every result with its command, seed, endpoints with build strings, blocks with hashes,
and the sha256 of every input and output file in this directory."""
import json, os, glob, hashlib, time
HERE = os.path.dirname(os.path.abspath(__file__))
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
L = lambda p: json.load(open(os.path.join(HERE, p)))
builds = L("out/build_strings.json")
def ranges(chain):
    out = []
    for f in sorted(glob.glob(os.path.join(HERE, "out", f"{chain}-*.json"))):
        for r in json.load(open(f)):
            if r.get("ok"):
                out.append(dict(file="out/" + os.path.basename(f), pre=r["pre"], post=r["post"], targetBlock=r.get("targetBlock"),
                                headerPre=r["headerPre"], headerPost=r["headerPost"], endpoints=r["endpoints"],
                                secondProviders=sorted({u for s in ("pre", "post") for u, a, b in r["second"][s] if a is True and b is True}),
                                raw=os.path.relpath(glob.glob(os.path.join(HERE, "raw", str(chain), f"*-{r.get('targetBlock', r['post'])}"))[0], HERE)))
            else:
                out.append(dict(file="out/" + os.path.basename(f), pre=r.get("pre"), post=r.get("post"), notClosed=(r.get("error") or "")[:160]))
    return out
cov = L("out/coverage.json"); canon = L("out/canonical.json")
m = dict(
    unit="established-l1", role="independent verifier", cycle=40, date="2026-11-30", dir="research/network-risk/cycles/040/established-l1.verify",
    note="Commands run from this directory with python3 (standard library only). Live ranges on BNB Chain and Polygon cannot be fetched again once the nodes prune the state (about 54 seconds on BNB Chain, 128 blocks on Polygon); the saved raw answers under raw/ are the input for a rerun, and `python3 recheck.py coverage` verifies every proof again against the saved headers and runs the model again without the network. Avalanche ranges can be fetched again from an archive endpoint.",
    tools=dict(python="3.13", libraries="none outside the standard library", sharedWithResearcher="nothing: no import from tools/opdiff or established-l1.work in vlib.py, model.py, replay.py, recheck.py. step3_fault.py, step3_where.py, step4_transient.py and cross.py import or read the researcher's files on purpose, read only."),
    seeds={"model.py self check": 20261130, "walker_check.py": 40, "live block choice": "none: the newest blocks with a PoolManager Swap or ModifyLiquidity log at the time of the run", "fault models": "deterministic, no seed"},
    buildStrings=builds,
    preregistration=dict(file="replication.json", sha256=sha(os.path.join(HERE, "replication.json")), writtenBefore="any capture; the researcher's result texts, scripts and captures were opened only after out/56-live2.json, out/137-live1.json and out/43114-hist.json existed"),
    results=[
        dict(id="R1", what="Avalanche: source model against words proven under settled roots", commands=["python3 avax_semantics.py", "python3 avax.py 101409373 --tag hist", "python3 avax.py 101292642 --tag hist", "python3 avax.py 101551252 --tag hist", "python3 avax.py 101262365 --tag hist", "python3 avax.py 101317580 --tag hist", "python3 avax_recent.py"],
             outputs=["out/avax_semantics.json", "out/43114-hist.json", "out/43114-recent.json"], coverage=cov["43114"], canonical=canon["43114"], ranges=ranges(43114),
             note="The first entry of out/43114-hist.json is the run before the storage key rule was applied; it stopped with a slot that was not proven and is kept as a record."),
        dict(id="R2", what="BNB Chain: source model against words proven under the roots of fresh blocks", commands=["python3 replay.py 56 live --count 3 --secs 120 --tag live1", "python3 replay.py 56 live --count 40 --secs 420 --back 60 --tag live2"],
             outputs=["out/56-live1.json", "out/56-live2.json"], coverage=cov["56"], canonical=canon["56"], ranges=ranges(56)),
        dict(id="R3", what="Polygon: source model against words proven under the roots of fresh blocks", commands=["python3 replay.py 137 live --count 25 --secs 400 --back 80 --tag live1", "python3 replay.py 137 live --count 45 --secs 540 --back 90 --tag live2"],
             outputs=["out/137-live1.json", "out/137-live2.json"], coverage=cov["137"], canonical=canon["137"], ranges=ranges(137)),
        dict(id="offline", what="every saved range verified and modelled again without the network; coverage table", commands=["python3 recheck.py coverage"], outputs=["out/coverage.json"]),
        dict(id="canonical", what="every header used is still the canonical block with the same root on another provider and at or below finalized", commands=["python3 canon.py"], outputs=["out/canonical.json"]),
        dict(id="own-faults", what="20 fault models planted in the verifier's own model, run on 103 saved ranges", commands=["python3 recheck.py faults"], outputs=["out/own_faults.json"]),
        dict(id="compare", what="verifier's proof walker and source model on the researcher's 362 saved captures", commands=["python3 cross.py 43114", "python3 cross.py 137", "python3 cross.py 56"], outputs=["out/cross_43114.json", "out/cross_137.json", "out/cross_56.json"],
             inputs="../established-l1.work/raw/<chain>/*.json as listed in ../established-l1.work/out/verify_<chain>.jsonl; their sha256 are in ../established-l1.work/MANIFEST.json"),
        dict(id="step3", what="one fault planted in an in-memory copy of the researcher's sevm.py: LT and GT compare as signed", commands=["python3 step3_fault.py", "python3 step3_where.py"], outputs=["out/step3_fault.json", "out/step3_where.json"]),
        dict(id="step4-transient", what="grade audit of cleared[3]: the researcher's check with the transient wipe removed in memory", commands=["python3 step4_transient.py"], outputs=["out/step4_transient.json"]),
        dict(id="step4-code", what="grade audit of cleared[4]: code hash through other providers and the verifier's keccak", commands=["python3 code_identity.py"], outputs=["out/code_identity.json"]),
        dict(id="finding-0", what="header version strings through providers the researcher did not use for the tally; Avalanche stake by version", commands=["python3 f0_headers.py 56 600 6", "python3 f0_headers.py 137 300 40", "curl -s https://glacier-api.avax.network/v1/networks/mainnet -o raw/findings/glacier_network.json"],
             outputs=["raw/findings/f0_headers_56.json", "raw/findings/f0_headers_137.json", "raw/findings/glacier_network.json"]),
        dict(id="finding-1", what="eth_getProof answers of nine BNB Chain endpoints", commands=["python3 f1_endpoints.py"], outputs=["raw/findings/bsc_getproof_endpoints.json"]),
        dict(id="walker", what="verifier's proof walker against tools/opdiff/anchor.py on saved proofs, and tampered proofs; seed 40", commands=["python3 ../../../tools/opdiff/anchor.py selftest", "python3 walker_check.py"], outputs=["out/walker_check.json"]),
        dict(id="probe", what="endpoint capabilities before the replications", commands=["python3 probe_endpoints.py <chain> <url> ..."], outputs=["out/probe_endpoints.json", "out/build_strings.json"]),
    ],
    sourcesFetched=L("out/sources_fetched.json") if os.path.exists(os.path.join(HERE, "out", "sources_fetched.json")) else [],
)
files = {}
for root, dirs, fs in os.walk(HERE):
    dirs[:] = [d for d in dirs if d != "__pycache__"]
    for f in fs:
        p = os.path.join(root, f); rel = os.path.relpath(p, HERE)
        if rel == "MANIFEST.json": continue
        files[rel] = sha(p)
m["sha256"] = dict(sorted(files.items()))
m["verdicts"] = dict(file="../established-l1.verdicts.json", sha256=sha(os.path.join(HERE, "..", "established-l1.verdicts.json")), command="python3 gen_verdicts.py && python3 ../../../tools/validate.py verdicts ../established-l1.verdicts.json")
m["writtenAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
json.dump(m, open(os.path.join(HERE, "MANIFEST.json"), "w"), indent=1)
print("files", len(files), "ranges", {r["id"]: len(r.get("ranges", [])) for r in m["results"] if "ranges" in r})
