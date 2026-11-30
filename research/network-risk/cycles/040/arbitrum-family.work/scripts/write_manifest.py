"""Write MANIFEST.json: for each result the command, seed, endpoint and build string, block number and hash, and the
sha256 of every input and output file. Large vector files are hashed, listed under "regenerable" and then removed."""
import json, os, hashlib, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.dirname(HERE)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()
J = lambda p: json.load(open(os.path.join(W, p)))
S = "<scratch>"   # a scratch directory outside the repository; the compiler trees built there are described under "compilers"
a = {c: J(f"raw/assertion-{c}.json") for c in ("42161", "4663", "99901")}
t = {c: J(f"raw/l2tie-{c}.json") for c in ("42161", "4663", "99901")}
ru = {c: J(f"raw/rollup-{c}.json") for c in ("42161", "4663", "99901")}
l13 = {c: J(f"raw/l1359-{c}.json") for c in ("42161", "4663", "99901")}
EP = {"42161": "https://arb1.arbitrum.io/rpc", "4663": "https://rpc.mainnet.chain.robinhood.com", "99901": "https://rpc.elysium.kinetiq.xyz"}
PARENT = {"42161": "https://ethereum-rpc.publicnode.com (second: https://eth.drpc.org)", "4663": "https://ethereum-rpc.publicnode.com (second: https://eth.drpc.org)", "99901": "https://rpc.hyperliquid.xyz/evm (second: https://hyperliquid.drpc.org)"}
results = []
for c in ("42161", "4663", "99901"):
    results.append({"id": f"rollup-state-{c}", "command": f"python3 scripts/rollup_state.py {c} && python3 scripts/rollup_slots.py {c}", "seed": None,
                    "endpoint": PARENT[c], "build": ru[c]["client"], "block": int(ru[c]["header"]["number"], 16), "blockHash": ru[c]["header"]["hash"],
                    "outputs": [f"raw/rollup-{c}.json"] + ([f"raw/rollup-slots-{c}.json"] if os.path.exists(os.path.join(W, f"raw/rollup-slots-{c}.json")) else []),
                    "note": "rollup_slots.py fails for 99901: HyperEVM serves no eth_getProof and its headers have a zero stateRoot" if c == "99901" else ""})
    results.append({"id": f"assertion-{c}", "command": f"python3 scripts/assertion.py {c} && python3 scripts/parent_receipts.py {c}", "seed": None,
                    "endpoint": PARENT[c] + "; L2 " + ", ".join(r["rpc"] for r in a[c]["l2"]), "build": "; ".join(r.get("client", "") for r in a[c]["l2"]),
                    "block": a[c]["l2"][0]["number"], "blockHash": a[c]["decoded"]["after"]["blockHash"],
                    "parentBlocks": {"pinned": a[c]["parentBlock"], "created": a[c]["creationBlock"], "confirmed": a[c]["confirmed"]["parentBlock"]},
                    "outputs": [f"raw/assertion-{c}.json", f"raw/parent-receipts-{c}.json", f"raw/parent-receipts-{c}-created.json", f"raw/parent-receipts-{c}-confirmed.json"]})
    results.append({"id": f"l2tie-{c}", "command": f"python3 scripts/l2tie.py {c} " + {"42161": "2000", "4663": "500", "99901": "300"}[c], "seed": None, "endpoint": EP[c], "build": t[c]["client"],
                    "block": t[c]["swapBlock"], "blockHash": t[c]["swapLog"]["blockHash"], "confirmedBlock": t[c]["confirmedBlock"], "confirmedHash": t[c]["confirmedHash"],
                    "proofProvider": {k: (t[c][k].get("provider"), t[c][k].get("client")) for k in ("proofAtSwapBlock", "proofAtConfirmedBlock")},
                    "outputs": sorted(os.path.relpath(p, W) for p in glob.glob(os.path.join(W, f"raw/l2tie-{c}*")))})
    results.append({"id": f"l1359-{c}", "command": ("BATCH=1 PAUSE=0.15 " if c == "99901" else "") + f"python3 scripts/l1359.py {c}", "seed": 1359, "endpoint": EP[c], "build": l13[c]["client"],
                    "block": l13[c]["block"], "blockHash": l13[c]["blockHash"], "outputs": [f"raw/l1359-{c}.json"]})
rx = J("raw/robinhood-extra.json")
results += [
 {"id": "robinhood-extra", "command": "inline python in the session log: eth_getBlockByHash of the confirmed hash on three providers, eth_getProof twenty blocks behind the head", "seed": None,
  "endpoint": "https://rpc.mainnet.chain.robinhood.com, https://robinhood-rpc.publicnode.com, https://robinhood.drpc.org", "build": rx["recentProof"]["client"],
  "block": rx["recentProof"]["block"], "blockHash": rx["recentProof"]["hash"], "outputs": ["raw/robinhood-extra.json"]},
 {"id": "validators", "command": "inline python in the session log: getValidators(), getStakerAddress(0), isValidator, eth_getCode at the pinned parent blocks", "seed": None, "endpoint": "parent chains as above", "build": "", "block": None, "blockHash": None, "outputs": ["raw/validators.json"]},
 {"id": "selfcheck-ethereum", "command": "python3 scripts/selfcheck.py", "seed": None, "endpoint": "https://ethereum-rpc.publicnode.com (second: https://eth.drpc.org)", "build": "reth/v2.11.0-b9abbcc/x86_64-unknown-linux-gnu", "block": [b["n"] for b in J("raw/selfcheck-ethereum.json")["blocks"]], "blockHash": [b["hash"] for b in J("raw/selfcheck-ethereum.json")["blocks"]], "outputs": ["raw/selfcheck-ethereum.json"]},
 {"id": "anchor-selftest", "command": "python3 research/network-risk/tools/opdiff/anchor.py selftest", "seed": None, "endpoint": None, "build": None, "block": None, "blockHash": None, "outputs": [], "note": "printed: selftest OK"},
 {"id": "goverify", "command": "cd scripts/goverify && go build -o ../../build/goverify . && ../../build/goverify ../../raw > ../../out/goverify.jsonl", "seed": None, "endpoint": None, "build": "go1.24.7", "block": None, "blockHash": None, "inputs": ["raw/"], "outputs": ["out/goverify.jsonl"]},
 {"id": "replay-wasm-read", "command": "curl -sL -o dl/cv61/replay.wasm https://github.com/OffchainLabs/nitro/releases/download/consensus-v61/replay.wasm; python3 -I scripts/wasm_read.py dl/cv61/replay.wasm out cv61-replay; python3 -I scripts/gopcln.py dl/cv61/replay.wasm out cv61-replay", "seed": None, "endpoint": None, "build": None, "block": None, "blockHash": None,
  "inputs": ["dl/cv61/replay.wasm", "dl/cv61/machine.v2.wavm.br"], "outputs": ["out/cv61-replay.sections.json", "out/cv61-replay.gofuncs.tsv", "out/cv61-replay.buildinfo.txt"]},
 {"id": "uint256-bodies", "command": "python3 -I scripts/wasmdis.py compare dl/cv61/replay.wasm build/u256-compiler-<name>.wasm github.com/holiman/uint256. out/u256-replay-vs-compiler-<name>.json for <name> in go1.25.9, go1.25.13, c9-plus-cl858581, c9-plus-prove13, c13-with-prove9; and against build/u256-go1.25.1.wasm, u256-go1.26.11.wasm, u256v124-go1.25.1.wasm",
  "seed": None, "endpoint": None, "build": None, "block": None, "blockHash": None, "inputs": ["dl/cv61/replay.wasm"] + sorted(os.path.relpath(p, W) for p in glob.glob(os.path.join(W, "build/u256*.wasm"))),
  "outputs": sorted(os.path.relpath(p, W) for p in glob.glob(os.path.join(W, "out/u256-replay-vs-*.json")))},
 {"id": "uint256-body-mutation", "command": "python3 -I scripts/wasm_mutate.py dl/cv61/replay.wasm build/u256-go1.25.1.wasm out/u256-mutation.json 40", "seed": 40, "endpoint": None, "build": None, "block": None, "blockHash": None, "outputs": ["out/u256-mutation.json"]},
 {"id": "handler-memory-jumpdest-bodies", "command": "python3 -I scripts/wasmdis.py pair dl/cv61/replay.wasm github.com/ethereum/go-ethereum/core/vm.<f> build/localrun2-<name>.wasm localrun/vmops.<f> (25 handlers); ... build/localrun3-<name>.wasm localrun/vmmem.<f> (memory); ... build/localrun-<name>.wasm localrun/vmjd.codeBitmapInternal",
  "seed": None, "endpoint": None, "build": None, "block": None, "blockHash": None, "inputs": sorted(os.path.relpath(p, W) for p in glob.glob(os.path.join(W, "build/localrun*.wasm"))),
  "outputs": sorted(os.path.relpath(p, W) for p in glob.glob(os.path.join(W, "out/handlers-*.jsonl")) + glob.glob(os.path.join(W, "out/memory-*.jsonl")))},
 {"id": "fingerprint", "command": "python3 scripts/fingerprint.py out/cv61-replay.gofuncs.tsv /workspace/go-ethereum/ dl/fork-f1c5f02 out/fingerprint-fork-f1c5f02.json (controls: dl/ctl-stock-v1.16.2, dl/ctl-fork-master)", "seed": None, "endpoint": None, "build": None, "block": None, "blockHash": None,
  "outputs": sorted(os.path.relpath(p, W) for p in glob.glob(os.path.join(W, "out/fingerprint-*.json")))},
 {"id": "prove-diagnostics", "command": "GOOS=wasip1 GOARCH=wasm go build -a -gcflags='github.com/holiman/uint256=-d=ssa/prove/debug=1' in build/u256harness with each compiler tree", "seed": None, "endpoint": None, "build": None, "block": None, "blockHash": None,
  "outputs": sorted(os.path.relpath(p, W) for p in glob.glob(os.path.join(W, "out/u256-prove-debug-*.txt")))},
 {"id": "issue82839-control", "command": "go run . in build/issue82839 with each compiler tree, natively and as wasip1 under node (inline node -e in the session log)", "seed": None, "endpoint": None, "build": None, "block": None, "blockHash": None,
  "outputs": sorted(os.path.relpath(p, W) for p in glob.glob(os.path.join(W, "build/issue82839-*.wasm"))), "note": "printed: go1.25.9 '0 1', c9-plus-cl858581 '0 0', go1.25.13 '1 1', the same natively and as wasm; the correct output is '0 0'"},
 {"id": "local-vectors-seed40", "command": "python3 scripts/vectors.py gen 40 20000 out/vec-seed40.bin out/vec-seed40.expected.bin 4000 raw/code/pm-42161.hex raw/code/pm-4663.hex raw/code/pm-99901.hex; node scripts/run_wasi.js build/localrun-<name>.wasm out/vec-seed40.bin out/vec-seed40.got-<name>.bin; python3 scripts/vectors.py check ...; node scripts/ref_bigint.js out/vec-seed40.bin out/vec-seed40.expected.bin",
  "seed": 40, "endpoint": None, "build": "node v22.23.5, python 3.13", "block": None, "blockHash": None, "note": "500,000 arithmetic records and 4,003 bytecodes; equal on go1.25.9, c9-plus-cl858581 and go1.25.13 builds, directly and through the handlers (op byte or 0x80, build/localrun2-<name>.wasm)"},
 {"id": "local-vectors-seed41", "command": "the same with seed 41, 100000 records per operation and 20000 bytecodes", "seed": 41, "endpoint": None, "build": "node v22.23.5, python 3.13", "block": None, "blockHash": None, "outputs": ["out/vec-seed41.log"], "note": "2,500,000 arithmetic records and 20,003 bytecodes; equal on the three builds, directly and through the handlers"},
 {"id": "local-vector-mutation", "command": "python3 scripts/vectors.py gen 42 4000 out/vec-seed42.bin out/vec-seed42.expected.bin 500 raw/code/pm-42161.hex; (both = plain file followed by the same records with 0x80 set in the op byte); python3 scripts/mutate_run.py build/localrun4-go1.25.9.wasm out/vec-seed42-both.bin out/vec-seed42-both.expected.bin out/localrun4-mutation-seed42.json 42 4; python3 scripts/mutate_reach.py build/localrun4-go1.25.9.wasm out/vec-seed42-both.bin out/vec-seed42-both.expected.bin out/localrun4-mutation-seed42.json out/localrun4-mutation-seed42-reach.json; the same on build/localrun2-go1.25.9.wasm (harness without the return value check)", "seed": 42, "endpoint": None, "build": "node v22.23.5", "block": None, "blockHash": None,
  "outputs": ["out/localrun4-mutation-seed42.json", "out/localrun4-mutation-seed42-reach.json", "out/localrun4-mutation-seed42.log", "out/localrun2-mutation-seed42.json", "out/localrun2-mutation-seed42-reach.json"]},
 {"id": "local-vectors-return-check", "command": "node scripts/run_wasi.js build/localrun4-<name>.wasm out/vec-seed<40|41>[-handlers].bin ...; python3 scripts/vectors.py check ...", "seed": "40 and 41", "endpoint": None, "build": "node v22.23.5", "block": None, "blockHash": None, "outputs": ["out/vec-localrun4.log"], "note": "12 of 12 runs equal: two seeds, direct and through the handlers, three compiler builds; localrun4 also checks that each handler returns nil data, nil error, one stack word and an unchanged pc"},
]
compilers = {
 "note": "Five compiler trees were built in a scratch directory: a copy of /usr/local/go1.25.1 with the 44 files listed in dl/go/compile-changed-files-1.25.1-1.25.13.json replaced by the files in dl/go/overlay/<tag>/, then 'go build -o pkg/tool/linux_amd64/compile cmd/compile' inside the copy.",
 "go1.25.9": "overlay go1.25.9", "go1.25.13": "overlay go1.25.13",
 "c9-plus-cl858581": "overlay go1.25.9, prove.go replaced by dl/go/go1.25.9-prove-with-cl858581.go",
 "c9-plus-prove13": "overlay go1.25.9, with prove.go, allocators.go, _gen/allocators.go and loopbce.go from overlay go1.25.13",
 "c13-with-prove9": "overlay go1.25.13, with those four files from overlay go1.25.9",
 "buildCommand": "GOFLAGS=-mod=mod GOPROXY=off GOTOOLCHAIN=local GOROOT=<tree> GOOS=wasip1 GOARCH=wasm <tree>/bin/go build -o build/<out>.wasm . (run in build/u256harness or build/localrun)"}
# hash, then drop the large regenerable files
regen = {}
for p in sorted(glob.glob(os.path.join(W, "out/vec-*.bin"))):
    regen[os.path.relpath(p, W)] = {"sha256": sha(p), "bytes": os.path.getsize(p)}
    if "--keep" not in sys.argv: os.remove(p)
files = {}
for root, _, fs in os.walk(W):
    if "/gocache" in root: continue
    for f in fs:
        p = os.path.join(root, f); rel = os.path.relpath(p, W)
        if rel == "MANIFEST.json": continue
        files[rel] = sha(p)
man = {"unit": "arbitrum-family", "cycle": 40, "date": "2026-11-30", "workDir": "research/network-risk/cycles/040/arbitrum-family.work",
       "tools": {"python": "3.13", "node": "v22.23.5", "go": "go1.24.7 (verifier), /usr/local/go1.25.1 (base of the compiler trees), cached toolchain go1.26.11 (control)"},
       "endpoints": {"42161": {"url": EP["42161"], "build": "nitro/v3.13.0-rc.9+b72783f-20261116T155937Z/linux-arm64/go1.27.3"},
                     "4663": {"url": EP["4663"], "build": "nitro/v3.13.0-rc.9+b72783f-20261116T155937Z/linux-amd64/go1.27.3 and linux-arm64"},
                     "99901": {"url": EP["99901"], "build": "nitro/vlocal+unknown-unknown/linux-amd64/go1.25.12"}},
       "results": results, "compilers": compilers,
       "regenerable": {"note": "vector files removed after hashing; scripts/vectors.py gen with the seed writes the same bytes (Python 3.13 random module); handlers files are the same records with 0x80 set in the op byte, 'both' files are the plain file followed by the handlers file", "files": regen},
       "files": files}
json.dump(man, open(os.path.join(W, "MANIFEST.json"), "w"), indent=1)
print("results", len(results), "files", len(files), "regenerable", len(regen))
