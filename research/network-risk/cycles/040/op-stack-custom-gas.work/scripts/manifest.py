"""Write MANIFEST.json: for each result the command, seed, endpoint with the build string it reported, block number and
hash, and the sha256 of every input and output file."""
import json, hashlib, os, glob
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def files(*pats):
    out = {}
    for pat in pats:
        for f in sorted(glob.glob(os.path.join(W, pat))):
            if os.path.isfile(f): out[os.path.relpath(f, W)] = sha(f)
    return out
J = lambda p: json.load(open(os.path.join(W, p)))
celo = "reth/v2.2.0-74cc8bb/x86_64-unknown-linux-gnu"; geth = "Geth/v0.1.0-untagged-c7ed55b8-20260817/linux-amd64/go1.24.13"; xl = "reth/v2.3.0-f60420a/x86_64-unknown-linux-gnu/xlayer/v0.0.7"
fcd = J("out/fcd.json"); br = J("out/blockrecon.json"); seg = J("out/segment.json"); who = J("out/who.json"); cx = J("out/census-xlayer.json"); cc = J("out/census-celo.json"); l5c = J("out/l5-celo.json"); l5x = J("out/l5-xlayer.json")
rec = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(W, "raw/recon/reconcile-*.json")))]
ties = [t for f in sorted(glob.glob(os.path.join(W, "out/l1tie-celo-part*.json"))) for t in json.load(open(f))["ties"]]
M = {"unit": "op-stack-custom-gas", "cycle": 40, "date": "2026-11-30", "workDir": "research/network-risk/cycles/040/op-stack-custom-gas.work",
     "cwdForCommands": "research/network-risk/cycles/040/op-stack-custom-gas.work",
     "buildStrings": {"https://forno.celo.org": [celo, geth + " (minority backend)"], "https://rpc.ankr.com/celo": celo, "https://rpc.xlayer.tech": xl, "https://ethereum-rpc.publicnode.com": "reth/v2.11.0-b9abbcc/x86_64-unknown-linux-gnu", "https://rpc.mevblocker.io": "Geth/v1.17.10-stable-1df30b18/linux-arm64/go1.27.3 (first probe), later 'MEVblocker'"},
     "buildNote": "build unchanged on forno.celo.org and rpc.xlayer.tech since the last recorded strings, no rerun of the battery, the script sets or the mined swap check owed",
     "results": []}
def R(**k): M["results"].append(k)
R(id="prereg", command="written by hand before any test", seed=None, outputs=files("prereg.json"))
R(id="anchor-selftest", command="python3 research/network-risk/tools/opdiff/anchor.py selftest", seed=None, result="selftest OK", inputs={"tools/opdiff/anchor.py": sha(os.path.join(W, "../../../tools/opdiff/anchor.py"))})
R(id="fee-currency-directory", command="python3 scripts/probe_fcd.py && python3 scripts/probe_fcd2.py", seed=None, endpoint="https://forno.celo.org", build=fcd["client"], block=fcd["block"], blockHash=fcd["blockHash"], inputs=files("scripts/probe_fcd.py", "scripts/probe_fcd2.py", "scripts/lib.py"), outputs=files("out/fcd.json"))
R(id="scan", command="python3 scripts/scan.py <from> <to> out/scan-*.json (scripts/scan_hist.sh for the 500,000 block files; out/scan-a.json for 83,829,496 to 84,129,476)", seed=None, endpoint="https://forno.celo.org", build=J("out/scan-summary.json")["clients"],
  blocks=[J("out/scan-summary.json")["from"], J("out/scan-summary.json")["to"]], inputs=files("scripts/scan.py", "scripts/scan_hist.sh"), outputs=files("out/scan-*.json", "out/cip64-pm-txs.json", "out/scan-hist.log"))
R(id="segment", command="python3 scripts/segment.py out/segment.json", seed=None, endpoint=[seg["endpointA"], seg["endpointB"]], build=[seg["clientA"], seg["clientB"]], blocks=[{"block": t["block"], "hash": t["blockHash"], "tx": t["tx"]} for t in seg["txs"]],
  inputs=files("scripts/segment.py", "scripts/lib.py", "out/cip64-pm-txs.json", "out/fcd.json"), outputs=files("out/segment.json", "raw/receipts/*.json"))
R(id="reconcile-by-proof", command="python3 scripts/reconcile.py <txhash> raw/recon   (five transactions, see blocks)", seed=None, endpoint=["https://forno.celo.org", "https://rpc.ankr.com/celo"],
  build=sorted({r["clientBefore"] for r in rec} | {r["clientAfter"] for r in rec} | {r["second"]["client"] for r in rec}),
  blocks=[{"tx": r["tx"], "block": r["block"], "hash": r["blockHash"], "parentHash": r["parentHash"], "stateRoot": r["stateRoot"], "parentStateRoot": r["parentStateRoot"]} for r in rec],
  inputs=files("scripts/reconcile.py", "scripts/segment.py", "scripts/anchor.py", "scripts/lib.py", "out/slots.json"), outputs=files("raw/recon/*.json", "out/reconcile-run1.txt", "out/reconcile-run2.txt"))
R(id="trace-second-method", command="python3 scripts/tracecheck.py out/tracecheck.json", seed=None, endpoint="https://celo.blockscout.com/api/v2/transactions/<hash>/raw-trace", build="explorer node, build not reported",
  inputs=files("scripts/tracecheck.py"), outputs=files("out/tracecheck.json", "raw/blockscout/*.json", "out/trace-vs-proof-83195653.json", "out/trace-vs-receipts.json"))
R(id="two-clients", command="python3 scripts/twoclients2.py out/twoclients2.json ; python3 scripts/twoclients2.py out/twoclients2-b.json <two hashes>", seed=None, endpoint="https://forno.celo.org", build=[celo, geth], inputs=files("scripts/twoclients2.py", "scripts/twoclients.py"), outputs=files("out/twoclients*.json", "out/twoclients2.txt"))
R(id="wider-reconciliation", command=f"python3 scripts/blockrecon.py out/blockrecon.json {br['low']} {br['high']} 300 {br['seed']}", seed=br["seed"], endpoint=[br["endpoint"], br["second"]], build=[br["clientBefore"], br["clientAfter"]], blocks=[br["low"], br["high"]],
  note="block hashes of all 1,279 blocks are inside out/blockrecon.json", inputs=files("scripts/blockrecon.py"), outputs=files("out/blockrecon.json", "out/blockrecon.txt"))
R(id="planted-faults", command="python3 scripts/faults.py", seed=4040, endpoint=None, inputs=files("scripts/faults.py", "raw/receipts/block-83195653.json", "raw/recon/headers-83195653.json", "raw/blockscout/0x50e07d10-raw-trace.json"), outputs=files("out/faults.json", "out/faults-before-fix.json"))
R(id="l1-tie-celo", command="python3 scripts/l1tie.py celo out/l1tie-celo-part<N>.json <blocks>   (part 4 with L2URL=https://rpc.ankr.com/celo)", seed=None, endpoint=["https://ethereum-rpc.publicnode.com", "https://rpc.mevblocker.io", "https://forno.celo.org", "https://rpc.ankr.com/celo"],
  blocks=[{"target": t["target"], "game": t["game"]["proxy"], "gameIndex": t["game"]["index"], "l2BlockOfGame": t["l2BlockOfGame"], "l2HashOfGame": t["l2HashOfGame"], "rootClaim": t["rootClaim"], "l1Block": t.get("l1Block"), "ok": t["ok"]} for t in ties],
  inputs=files("scripts/l1tie.py"), outputs=files("out/l1tie-celo*.json", "out/l1tie-celo*.txt", "out/l1tie-xlayer.txt"))
R(id="l1-dispute-path", command="python3 scripts/l1probe.py celo 0xc5c5D157928BDBD2ACf6d0777626b6C75a9EAEDC out/l1-celo.json ; python3 scripts/l1probe.py xlayer 0x64057ad1DdAc804d0D26A7275b193D9DACa19993 out/l1-xlayer.json ; python3 scripts/who.py out/who.json ; python3 scripts/census.py celo 150 out/census-celo.json ; python3 scripts/census.py xlayer 120 out/census-xlayer.json ; inline probes that wrote out/access.json, out/access2.json, out/xlayer-other-games.json, out/l1-collateral.json",
  seed=None, endpoint=["https://ethereum-rpc.publicnode.com", "https://rpc.mevblocker.io"], build=who["providers"], blocks=[{"file": f, "l1Block": J(f)["l1Block"], "l1Hash": J(f).get("l1Hash")} for f in ("out/l1-celo.json", "out/l1-xlayer.json", "out/who.json", "out/census-celo.json", "out/census-xlayer.json", "out/access.json", "out/access2.json", "out/xlayer-other-games.json", "out/l1-collateral.json")],
  anchors={"celo": cc["anchor"], "xlayer": cx["anchor"]}, inputs=files("scripts/l1probe.py", "scripts/who.py", "scripts/census.py"), outputs=files("out/l1-*.json", "out/l1-*.txt", "out/who.json", "out/census-*.json", "out/access*.json", "out/xlayer-other-games.json"))
R(id="l5-celo", command="cd research/network-risk/tools/opdiff && python3 anchor.py verify https://forno.celo.org 0x288dc841A52FCA2707c6947B3A777c5E56cd87BC latest 0 1 2 --second https://rpc.ankr.com/celo", seed=None, endpoint="https://forno.celo.org", build=l5c["client"], block=l5c["block"], blockHash=l5c["hash"], outputs=files("out/anchor-celo-pm.json", "out/l5-celo.json"))
R(id="l5-xlayer", command="inline read of eth_getCode, owner(), protocolFeeController(), slots 0 and 2 at one block; eth_getProof refused by the endpoints", seed=None, endpoint="https://rpc.xlayer.tech", build=xl, block=l5x["block"], blockHash=l5x["hash"], outputs=files("out/l5-xlayer.json", "out/anchor-xlayer-pm.json"))
R(id="client-source", command="curl https://raw.githubusercontent.com/celo-org/celo-kona/refs/tags/celo/reth-v1.0.10/{Cargo.lock,crates/celo-revm/src/handler.rs,crates/celo-revm/src/contracts/erc20.rs} and the same handler and lock at tag celo/reth-v1.0.9", seed=None, outputs=files("dl/celo-kona/*"))
R(id="summary", command="python3 scripts/consolidate.py", seed=None, inputs=files("scripts/consolidate.py"), outputs=files("out/summary.json"))
R(id="left-by-earlier-attempt", note="files dated 28 November in out/ (battery.log, pmdiff.log, swaps.log), raw/*.html, replay/ and scripts/replay.sh, scripts/runall.sh are routine reruns of an earlier attempt. They are not used by any result of this cycle.", outputs=files("out/battery.log", "out/pmdiff.log", "out/swaps.log", "raw/*.html", "replay/*", "scripts/replay.sh", "scripts/runall.sh"))
json.dump(M, open(os.path.join(W, "MANIFEST.json"), "w"), indent=1)
print("results", len(M["results"]), "files hashed", sum(len(r.get("inputs", {})) + len(r.get("outputs", {})) for r in M["results"]))
