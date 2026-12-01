"""Write MANIFEST.json: for each result the command, seed, endpoints with the build string they reported, block numbers and
hashes, and the sha256 of every input and output file of this work directory."""
import hashlib, json, os, time
W = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); os.chdir(W)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
files = {}
for root, dirs, fs in os.walk("."):
    dirs[:] = [d for d in dirs if d != "__pycache__"]
    for f in sorted(fs):
        p = os.path.join(root, f)[2:]
        if p == "MANIFEST.json": continue
        files[p] = {"sha256": sha(p), "bytes": os.path.getsize(p)}
S = json.load(open("out/arc_summary.json")); th = json.load(open("out/tempo_head.json")); rc = json.load(open("out/recheck.json")); own = json.load(open("out/arc_owner_proof.json"))
ARCB = {"https://rpc.mainnet.arc.io": "arc/v1, arc_getVersion v0.8.6-rc1 (37812c61)", "https://arc.drpc.org": "Geth/v10.0.0/drpc, arc_getVersion v0.8.6 (8e8edb7a)",
        "https://arc-rpc.publicnode.com": "reth/v2.2.0-508cbdf/x86_64-unknown-linux-gnu, arc_getVersion v0.8.5 (602eed3b)", "https://arc.gateway.tenderly.co": "Tenderly/1.0 (probe only)"}
transitions = []
for d in ("t1", "t2", "t3"):
    for l in open("raw/5042/%s/verdicts.jsonl" % d):
        r = json.loads(l)
        if r.get("ok"):
            transitions.append({"file": "raw/5042/%s/%s" % (d, r["file"]), "sha256": files["raw/5042/%s/%s" % (d, r["file"])]["sha256"], "preBlock": r["preHeader"]["number"], "preHash": r["preHeader"]["hash"], "preStateRoot": r["preHeader"]["stateRoot"],
                                "preProofFrom": r["preHeader"]["proofFrom"], "postBlock": r["postHeader"]["number"], "postHash": r["postHeader"]["hash"], "postStateRoot": r["postHeader"]["stateRoot"], "postProofFrom": r["postHeader"]["proofFrom"],
                                "txs": [t["tx"] for t in r["txs"]]})
PY = "PYTHONDONTWRITEBYTECODE=1 python3"
results = [
 {"id": "probe", "what": "capabilities and build strings of Arc endpoints, PoolManager activity, proof latency", "command": ["python3 scripts/probe.py 5042", "python3 scripts/probe2.py"], "seed": None, "endpoints": ARCB, "outputs": ["out/probe_5042.json"]},
 {"id": "tempo-release", "what": "release assets, checksums, signature", "command": ["curl -sSL -o dl/tempo/<asset> https://download.tempo.xyz/binaries/v1.19.2/<asset> for each asset of dl/tempo/assets.txt", "sha256sum dl/tempo/*.tar.gz; cat dl/tempo/*.sha256",
   "curl -o dl/tempo-key/key.asc 'https://keyserver.ubuntu.com/pks/lookup?op=get&search=0xEE3C5D41EA963E896F310EC3CBBFA54B20D33446'; gpg --import dl/tempo-key/key.asc; gpg --verify dl/tempo/<archive>.asc dl/tempo/<archive>",
   "tar -xzf dl/tempo/tempo-v1.19.2-x86_64-unknown-linux-gnu.tar.gz -C dl/tempo-x86; tar -xzf dl/tempo/tempo-v1.19.2-aarch64-unknown-linux-gnu.tar.gz -C dl/tempo-arm64 (binaries never executed)"],
  "seed": None, "endpoints": {"https://download.tempo.xyz/binaries/v1.19.2/": "static files", "https://keyserver.ubuntu.com": "static"}, "inputs": sorted(p for p in files if p.startswith("dl/tempo/") or p.startswith("dl/tempo-key/")), "outputs": sorted(p for p in files if p.startswith(("dl/tempo-x86/", "dl/tempo-arm64/")))},
 {"id": "tempo-lock", "what": "lockfile and installer at the tag", "command": ["curl -o dl/tempo-src/Cargo.lock https://raw.githubusercontent.com/tempoxyz/tempo/tempo%2Fv1.19.2/Cargo.lock (also Cargo.toml, tempoup/tempoup, commit c0c9372 and main copies)"], "seed": None,
  "endpoints": {"https://raw.githubusercontent.com/tempoxyz/tempo/tempo%2Fv1.19.2/": "git tag tempo/v1.19.2, commit c0c937211e0d48dff569c0855931b1645207ddd8 by the binary's own string"}, "outputs": sorted(p for p in files if p.startswith("dl/tempo-src/"))},
 {"id": "binscan", "what": "crate versions named in the binaries against the lockfile, two methods", "command": [PY + " scripts/binscan.py dl/tempo-x86/tempo-v1.19.2-x86_64-unknown-linux-gnu dl/tempo-src/Cargo.lock out/binscan_x86.json", PY + " scripts/binscan.py dl/tempo-arm64/tempo-v1.19.2-aarch64-unknown-linux-gnu dl/tempo-src/Cargo.lock out/binscan_arm64.json",
   "sh scripts/binscan_b.sh dl/tempo-x86/tempo-v1.19.2-x86_64-unknown-linux-gnu dl/tempo-src/Cargo.lock out/binscan_b_x86 > out/binscan_b_x86.txt", "sh scripts/binscan_b.sh dl/tempo-arm64/tempo-v1.19.2-aarch64-unknown-linux-gnu dl/tempo-src/Cargo.lock out/binscan_b_arm64 > out/binscan_b_arm64.txt",
   PY + " scripts/binfaults.py dl/tempo-x86/tempo-v1.19.2-x86_64-unknown-linux-gnu dl/tempo-src/Cargo.lock <scratch dir> out/binfaults.json"], "seed": None, "endpoints": {}, "outputs": ["out/binscan_x86.json", "out/binscan_arm64.json", "out/binscan_b_x86.txt", "out/binscan_b_arm64.txt", "out/binfaults.json"]},
 {"id": "locations", "what": "panic locations of ruint and evm2 from the relocation tables, against pinned and other sources", "command": [PY + " scripts/locs.py dl/tempo-x86/tempo-v1.19.2-x86_64-unknown-linux-gnu out/locs_x86.json ruint-1.21.1/ evm2-c00e9c4c9ea851d3/7c9f3b6/", PY + " scripts/locs.py dl/tempo-arm64/tempo-v1.19.2-aarch64-unknown-linux-gnu out/locs_arm64.json ruint-1.21.1/ evm2-c00e9c4c9ea851d3/7c9f3b6/",
   "curl -o dl/crates/ruint-<v>.crate https://static.crates.io/crates/ruint/ruint-<v>.crate for v in 1.21.1 1.21.0 1.20.0 1.17.2 1.16.0, untarred under dl/ruint-<v>", "evm2 files named by the locations fetched from https://raw.githubusercontent.com/DaniPopes/evm2/7c9f3b6deb23005fc84596ba1b13a6492d942014/<path> and from main",
   PY + " scripts/loccheck.py out/locs_x86.json dl/ruint-1.21.1/ruint-1.21.1 dl/evm2-7c9f3b6 pinned (and the other source trees; lines appended to out/loccheck.jsonl)"], "seed": None, "endpoints": {"https://static.crates.io": "static", "https://raw.githubusercontent.com/DaniPopes/evm2": "revision 7c9f3b6deb23005fc84596ba1b13a6492d942014 and main"},
  "outputs": ["out/locs_x86.json", "out/locs_arm64.json", "out/loccheck.jsonl", "out/crate_checksums.json"]},
 {"id": "tempo-t14", "what": "source at the tag crawled by module tree and read for T14 gates; head and block time", "command": [PY + " scripts/crawl.py tempo/v1.19.2 dl/tempo-tree bin/tempo crates/alloy crates/chainspec crates/consensus crates/evm crates/hardfork crates/node crates/payload/builder crates/payload/types crates/precompiles crates/precompiles-macros crates/primitives crates/contracts crates/transaction-pool crates/ext crates/node-launcher crates/state-bloat",
   "grep -rn is_t14 dl/tempo-tree --include=*.rs"], "seed": None, "endpoints": {"https://rpc.mainnet.tempo.xyz": th["client"]}, "block": {"number": th["head"], "hash": th["hash"], "timestamp": th["timestamp"]}, "outputs": ["out/crawl.log", "out/tempo_head.json"] + sorted(p for p in files if p.startswith("dl/tempo-tree/"))},
 {"id": "arc-capture", "what": "eth_getProof answers at the head for a watch set asked blind", "command": [PY + " scripts/watchset.py 20000 out/watchset1.json; " + PY + " scripts/arccap.py out/watchset1.json 9 raw/5042/live1 1800", PY + " scripts/watchset.py 20000 out/watchset2.json; " + PY + " scripts/arccap.py out/watchset2.json 10 raw/5042/live2 2600",
   "ML_FIRST=1 " + PY + " scripts/watchset.py 40000 out/watchset3.json; " + PY + " scripts/arccap.py out/watchset3.json 9 raw/5042/live3 3600", PY + " scripts/arcbuild.py headers raw/5042/live<n>"], "seed": None, "endpoints": ARCB, "captures": S["captures"],
  "outputs": sorted(p for p in files if p.startswith("raw/5042/live")) + ["out/watchset0.json", "out/watchset1.json", "out/watchset2.json", "out/watchset3.json"]},
 {"id": "arc-transitions", "what": "transition files, call tree witnesses, verification, reduction", "command": [PY + " scripts/arcbuild.py build raw/5042/live2 raw/5042/t2 0 400 8", PY + " scripts/arcbuild.py select raw/5042/live<n> out/select_live<n>.json", PY + " scripts/arcbuild.py pairs raw/5042/live1 raw/5042/t1 out/rare_live1.json 8",
   PY + " scripts/arcbuild.py pairs raw/5042/live3 raw/5042/t3 out/pairs_live3.json 8", PY + " scripts/arcbuild.py pairs raw/5042/live2 raw/5042/t2 out/pairs_live2_rest.json 8 (stopped before the end of the list)", "sh scripts/arcrun.sh raw/5042/t<n>  (runs scripts/arcverify.py --reduce on each file)", PY + " scripts/summ.py"],
  "seed": None, "endpoints": ARCB, "transitions": transitions, "outputs": ["out/arc_summary.json"] + sorted(p for p in files if p.startswith(("raw/5042/t1/", "raw/5042/t2/", "raw/5042/t3/")))},
 {"id": "arc-second-engine", "what": "replay with pyevm.py, witness against receipts, later reread of headers", "command": [PY + " scripts/arcengine2.py raw/5042/t1 raw/5042/t2 raw/5042/t3 out/engine2.jsonl", PY + " scripts/arcwitlogs.py raw/5042/t1 raw/5042/t2 raw/5042/t3 out/witness_logs.jsonl", PY + " scripts/arcrecheck.py raw/5042/t1 raw/5042/t2 raw/5042/t3 out/recheck.json"],
  "seed": None, "endpoints": {u: v for u, v in ARCB.items() if "tenderly" not in u}, "finalizedAtReread": rc["finalized"], "outputs": ["out/engine2.jsonl", "out/witness_logs.jsonl", "out/recheck.json"]},
 {"id": "arc-faults", "what": "planted faults in the replay interpreter", "command": [PY + " scripts/arcfaults.py selftest", PY + " scripts/arcfaults.py systematic raw/5042/t1 raw/5042/t2 raw/5042/t3 out/faults_systematic.json", PY + " scripts/arcfaults.py random raw/5042/t2 400 41 out/faults_random_anybit_t2_seed41.json", PY + " scripts/arcfaults.py random raw/5042/t2 400 41 out/faults_random_lsb_t2_seed41.json lsb"],
  "seed": 41, "endpoints": {}, "outputs": ["out/faults_systematic.json", "out/faults_random_anybit_t2_seed41.json", "out/faults_random_lsb_t2_seed41.json"]},
 {"id": "arc-owner", "what": "owner, controller, balance and code hash by proof", "command": ["inline python (see out/arc_owner_proof.json): last answer of raw/5042/live3 verified with mpt.walk_proof and anchor.verify_proof against the header of its root"], "seed": None, "endpoints": {u: v for u, v in ARCB.items() if "tenderly" not in u},
  "block": {"number": own["block"], "hash": own["hash"], "stateRoot": own["stateRoot"]}, "outputs": ["out/arc_owner_proof.json"]},
 {"id": "gateway", "what": "Circle Gateway API without credentials; Arc pending pool", "command": ["curl -o dl/circle/gateway.yaml https://developers.circle.com/openapi/gateway.yaml", "GET https://gateway-api.circle.com/v1/info, /v1/transfer/<uuid>, /v1/transfer/not-a-uuid, /v1/transfer, /v1/transfers, /v1/transferSpec/<hash from an AttestationUsed log of 0x2222222d7164433c4C09B0b0D809a9b52C04C205>", "txpool_status x6 and txpool_content on https://arc-rpc.publicnode.com"],
  "seed": None, "endpoints": {"https://gateway-api.circle.com": "Circle Gateway API, mainnet", "https://arc-rpc.publicnode.com": ARCB["https://arc-rpc.publicnode.com"]}, "outputs": ["out/gateway_api.json", "dl/circle/gateway.yaml"]},
 {"id": "tempo-pm-proof", "what": "Tempo PoolManager account, owner slot and code hash by proof at a finalized block, header compared on four providers", "command": ["inline python (see out/tempo_pm_proof.json): eth_getProof at the finalized block of https://rpc.mainnet.tempo.xyz verified with mpt.walk_proof and anchor.verify_proof; eth_getBlockByNumber on tempo.drpc.org, tempo-rpc.publicnode.com, tempo.gateway.tenderly.co, rpc.tempo.xyz"],
  "seed": None, "endpoints": {"https://rpc.mainnet.tempo.xyz": th["client"], "https://tempo-rpc.publicnode.com": "tempo/v1.19.1-a9d6748/x86_64-unknown-linux-gnu", "https://tempo.drpc.org": "Geth/v10.0.0/drpc", "https://tempo.gateway.tenderly.co": "Tenderly/1.0"}, "outputs": ["out/tempo_pm_proof.json"]},
 {"id": "final-verify", "what": "one clean pass of the verifier over every kept transition file", "command": [PY + " scripts/arcverify.py raw/5042/t1/3*.json raw/5042/t2/3*.json raw/5042/t3/3*.json > out/final_verify_all.jsonl"], "seed": None, "endpoints": {}, "outputs": ["out/final_verify_all.jsonl"]},
 {"id": "selftests", "what": "proof verifier selftests", "command": ["python3 research/network-risk/tools/opdiff/anchor.py selftest  -> selftest OK", "python3 -c 'import mpt; mpt.selftest()' in cycles/040/established-l1.work -> mpt selftest OK"], "seed": None, "endpoints": {}, "outputs": []},
]
note = ("Times are those of this machine's clock on 2026-11-30. The transition files of ranges that could not be decided were removed after their sha256 was written to raw/5042/t<n>/removed.sha256; their verdict lines stay in verdicts.jsonl. "
        "One run of arcbuild.py in pairs mode wrapped the recorder class once per call and wrote nested trees; its 21 files were removed, the log kept as out/arcbuild_t1_rare.faulty-run.log, and the pairs rebuilt after the fix. "
        "The capture of live2 was first mapped to headers after 215 answers (out/headers_live2_first215.json) and again after all 416.")
json.dump({"unit": "stablecoin-l1", "cycle": 41, "writtenAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "note": note, "results": results, "files": files}, open("MANIFEST.json", "w"), indent=1)
print("MANIFEST.json", len(files), "files", len(transitions), "transitions")
