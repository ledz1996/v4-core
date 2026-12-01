"""Write MANIFEST.json: for each result the command, seed, endpoints with build strings, block, and sha256 of files."""
import os, sys, json, hashlib, glob
work = os.path.abspath(sys.argv[1]); os.chdir(work)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def files(*patterns):
    out = {}
    for pat in patterns:
        for p in sorted(glob.glob(pat, recursive=True)):
            if os.path.isfile(p): out[p] = sha(p)
    return out
def tree(d):
    """One digest for a directory of many small files: sha256 over 'relative path NUL file sha256 LF' in sorted order."""
    h = hashlib.sha256(); n = 0
    for root, _, fs in sorted(os.walk(d)):
        for f in sorted(fs):
            if f.startswith("._"): continue
            p = os.path.join(root, f); h.update(os.path.relpath(p, d).encode() + b"\0" + sha(p).encode() + b"\n"); n += 1
    return {"files": n, "treeSha256": h.hexdigest()}
T1, T2 = "20261130T180715Z", open("out/second-tag.txt").read().strip()
lc1, lc2 = json.load(open(f"out/lc-{T1}.json")), json.load(open(f"out/lc-{T2}.json"))
EP = {"beacon": {"https://ethereum-beacon-api.publicnode.com": json.load(open(f"raw/version-publicnode-{T1}.json"))["data"]["version"],
                 "https://lodestar-mainnet.chainsafe.io": json.load(open(f"raw/version-lodestar-{T1}.json"))["data"]["version"]},
      "checkpointz": {os.path.basename(f).split("-")[2]: (json.load(open(f))["data"].get("public_url"), json.load(open(f))["data"]["version"]["full"]) for f in sorted(glob.glob("raw/cpz-status-*.json"))},
      "execution": {"https://ethereum-rpc.publicnode.com": "reth/v2.11.0-b9abbcc/x86_64-unknown-linux-gnu (headers, logs, eth_config; answers eth_getProof at these blocks with HTTP 403 'Archive requests require a personal token')",
                    "https://rpc.mevblocker.io": "answers 'MEVblocker' to web3_clientVersion; one batch at 18:06Z answered Geth/v1.17.10-stable-1df30b18/linux-arm64/go1.27.3. The string changed inside the session, so this endpoint is not a gate for 'build unchanged'. Used for proofs, code, receipts.",
                    "https://eth-mainnet.public.blastapi.io": "reth/v2.10.0-f5192ac/x86_64-unknown-linux-gnu (second proofs and headers)",
                    "https://eth.drpc.org": "Geth/v10.0.0/drpc (second header at 18:19Z only; eth_getProof refused with 'Unknown state')"}}
def blk(l): return {"number": l["signed"]["executionBlockNumber"], "hash": l["signed"]["executionBlockHash"], "stateRoot": l["signed"]["executionStateRoot"],
                    "beaconSlot": l["signed"]["slot"], "beaconRoot": l["signed"]["beaconRoot"]}
B1, B2 = blk(lc1), blk(lc2)
scripts = files("scripts/*.py", "scripts/go/go.mod", "scripts/go/go.sum", "scripts/go/*/main.go", "../../../tools/opdiff/anchor.py", "../../../tools/opdiff/evm.py")
R = []
def res(id, what, command, inputs, outputs, seed=None, endpoints=None, block=None):
    R.append({"id": id, "what": what, "command": command, "seed": seed, "endpoints": endpoints, "block": block, "inputs": inputs, "outputs": outputs})
res("bls-outside-vectors", "bls381.py against RFC 9380 J.10.1, bls12-381-tests v0.1.2 and consensus-spec-tests v1.5.0 general",
    "python3 scripts/test_bls.py dl/rfc/rfc9380.txt dl/cst-general dl/bls12381tests out/test_bls.json",
    {**files("dl/rfc/rfc9380.txt", "dl/cst-general/general.tar.gz", "dl/bls12381tests/bls_tests_json.tar.gz"),
     "source urls": ["https://www.rfc-editor.org/rfc/rfc9380.txt", "https://github.com/ethereum/consensus-spec-tests/releases/download/v1.5.0/general.tar.gz",
                     "https://github.com/ethereum/bls12-381-tests/releases/download/v0.1.2/bls_tests_json.tar.gz"]}, files("out/test_bls.json"), seed=41)
res("ssz-outside-vectors", "ssz.py against 90 ssz_static cases (deneb, electra, fulu) of consensus-spec-tests master",
    "python3 scripts/fetch_ssz_static.py dl/ssz_static && python3 scripts/test_ssz.py dl/ssz_static out/test_ssz.json",
    {"dl/ssz_static": tree("dl/ssz_static"), **files("dl/ssz_static/index.json")}, files("out/test_ssz.json"))
res("gnark-build", "second BLS implementation and second light client verifier, gnark-crypto v0.19.2 from proxy.golang.org, checked by go against sum.golang.org (go.sum)",
    "cd scripts/go && GOMODCACHE=$PWD/../../build/gomod GOCACHE=$PWD/../../build/gocache GOTOOLCHAIN=local GOFLAGS=-mod=mod go build -o ../../build/bin/gnarkverify ./gnarkverify && go build -o ../../build/bin/golc ./golc",
    files("scripts/go/go.mod", "scripts/go/go.sum", "scripts/go/*/main.go"), files("build/bin/gnarkverify", "build/bin/golc"))
for tag, b, l in ((T1, B1, lc1), (T2, B2, lc2)):
    res(f"lc-{tag}", "sync committee signature chain T0 -> period update -> T1 -> finality updates of two operators, with planted faults",
        f"python3 scripts/run_lc.py . {tag} out/lc-{tag}.json out/blsjobs-{tag}.json",
        {**files(f"raw/fu-*-{tag}.json", "raw/bootstrap-15769152-*.json", "raw/bootstrap-15769760-*.json", "raw/updates-1923-3-*.json", "raw/genesis-*.json", "raw/cpz-slots-*.json",
                 "dl/specs/configs_mainnet.yaml", "dl/specs/ethereum_go-ethereum_master_beacon_params_networks.go", "dl/rfc/rfc9380.txt"),
         "urls": ["<beacon>/eth/v1/beacon/light_client/finality_update", "<beacon>/eth/v1/beacon/light_client/bootstrap/<root>", "<beacon>/eth/v1/beacon/light_client/updates?start_period=1923&count=3",
                  "<beacon>/eth/v1/beacon/genesis", "<checkpointz>/checkpointz/v1/beacon/slots", "https://raw.githubusercontent.com/ethereum/consensus-specs/master/configs/mainnet.yaml",
                  "https://raw.githubusercontent.com/ethereum/go-ethereum/master/beacon/params/networks.go"]},
        files(f"out/lc-{tag}.json", f"out/blsjobs-{tag}.json"), endpoints={"beacon": EP["beacon"], "checkpointz": EP["checkpointz"]}, block=b)
    res(f"gnark-{tag}", "every BLS job of the run repeated with gnark-crypto, and gnark-crypto on 53 outside vectors",
        f"python3 scripts/cmp_gnark.py build/bin/gnarkverify dl/cst-general dl/bls12381tests out/blsjobs-{tag}.json out/gnark-{tag}.json", files(f"out/blsjobs-{tag}.json"), files(f"out/gnark-{tag}.json"), block=b)
    res(f"golc-{tag}", "the whole finality check repeated by the Go verifier (own SSZ, gnark BLS, fork schedule typed from go-ethereum)",
        f"for op in publicnode lodestar; do build/bin/golc $(sed -n 1p raw/roots.txt) raw/bootstrap-15769760-$op.json - raw/fu-$op-{tag}.json > out/golc-$op-{tag}.json; done",
        files(f"raw/fu-*-{tag}.json", "raw/bootstrap-15769760-*.json", "raw/roots.txt"), files(f"out/golc-*-{tag}.json"), block=b)
res("golc-faults", "ten planted input faults for the Go verifier", f"python3 scripts/golc_faults.py . {T1} out/golc-faults.json", files(f"raw/fu-publicnode-{T1}.json", "raw/bootstrap-15769760-publicnode.json"), files("out/golc-faults.json"))
res("walk-geth-checkpoint", "325 committee handovers from the checkpoint root in go-ethereum's source (slot 13,108,192, period 1600) to period 1925, Python",
    "python3 scripts/fetch_updates.py https://lodestar-mainnet.chainsafe.io 1600 1925 raw/updates-1600-1925-lodestar.json.gz > out/fetch-updates-lodestar.json; (same for publicnode); "
    "curl -s https://lodestar-mainnet.chainsafe.io/eth/v1/beacon/light_client/bootstrap/$(cat dl/geth/checkpoint_mainnet-v1.17.10.hex) -o raw/bootstrap-geth-checkpoint-lodestar.json; "
    f"python3 scripts/walk.py . out/lc-{T1}.json out/walk-geth-checkpoint.json 4",
    {**files("dl/geth/*.hex", "raw/bootstrap-geth-checkpoint-lodestar.json", "raw/updates-1600-1925-*.json.gz", "out/fetch-updates-*.json"),
     "urls": ["https://raw.githubusercontent.com/ethereum/go-ethereum/<master|v1.17.10|v1.17.9|v1.17.8|v1.17.5|v1.17.0|v1.16.7>/beacon/params/checkpoint_mainnet.hex"]},
    files("out/walk-geth-checkpoint.json"), endpoints=EP["beacon"])
res("golc-walk", "the same walk by the Go verifier, on Lodestar's updates and on a set that prefers publicnode's update for each period it serves",
    f"build/bin/golc $(cat dl/geth/checkpoint_mainnet-v1.17.10.hex) raw/bootstrap-geth-checkpoint-lodestar.json raw/updates-1600-1925-lodestar.json.gz raw/fu-publicnode-{T1}.json > out/golc-walk-geth-checkpoint.json; "
    f"build/bin/golc $(cat dl/geth/checkpoint_mainnet-v1.17.10.hex) raw/bootstrap-geth-checkpoint-lodestar.json raw/updates-1600-1925-merged-publicnode-first.json.gz raw/fu-lodestar-{T2}.json > out/golc-walk-geth-checkpoint-merged.json",
    files("raw/updates-1600-1925-*.json.gz", "raw/bootstrap-geth-checkpoint-lodestar.json"), files("out/golc-walk-geth-checkpoint*.json"))
for tag, b in ((T1, B1), (T2, B2)):
    n = b["number"]
    res(f"exec-tie-{n}", "PoolManager account, code, slots, pool words, receipts root, EIP-4788 and EIP-2935 words under the signed execution header, with planted proof and receipt faults",
        f"python3 scripts/exec_tie.py . out/lc-{tag}.json out/exec-tie-{n}.json https://rpc.mevblocker.io https://eth-mainnet.public.blastapi.io",
        {**files(f"out/lc-{tag}.json", f"raw/header-{n}.json", f"raw/receipts-{n}.json", f"raw/proof-pm-{n}*.json", f"raw/proof-4788-{n}.json", f"raw/proof-2935-{n}.json", f"raw/code-pm-{n}.bin",
                 "../../../build/PoolManager.json")}, files(f"out/exec-tie-{n}.json"),
        endpoints={k: EP["execution"][k] for k in ("https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io")}, block=b)
res("anchor-pm", "tools/opdiff/anchor.py selftest and verify on the PoolManager at the signed block; its header state root equals the signed one",
    "python3 ../../../tools/opdiff/anchor.py selftest; python3 ../../../tools/opdiff/anchor.py verify https://rpc.mevblocker.io 0x000000000004444c5dc75cB358380D2e3dE08A90 26529710 <20 slots of out/exec-tie-26529710.json> --second https://eth-mainnet.public.blastapi.io > out/anchor-pm-26529710.json",
    files("../../../tools/opdiff/anchor.py"), files("out/anchor-pm-26529710.json", "out/cast-keccak-code.txt"), block=B1)
res("h2-tie", "cycle 40's Ethereum blocks 26,527,059 and 26,527,155 under the signed block: parent hash walk of 2,652 headers, EIP-2935 words, Arbitrum rollup slots, Celo game code and slot 0",
    f"python3 scripts/h2_tie.py . out/lc-{T1}.json out/h2-tie-26529710.json https://ethereum-rpc.publicnode.com https://rpc.mevblocker.io https://eth-mainnet.public.blastapi.io",
    {**files("raw/headers-26527059-26529710.json", "raw/proof-2935-targets-26529710.json", "raw/proof-0x4dceb440-*.json", "raw/proof-0xab2f712d-*.json",
             "../../040/arbitrum-family.work/raw/rollup-slots-42161.json", "../../040/op-stack-custom-gas.work/out/l1tie-celo-inwindow.json")},
    files("out/h2-tie-26529710.json"), endpoints=EP["execution"], block=B1)
res("link", "the first signed block and the trusted beacon roots T0 and T1 as system contract words under the second signed state root",
    f"python3 scripts/link_tie.py . out/lc-{T1}.json out/lc-{T2}.json out/link-26529710-26529805.json https://rpc.mevblocker.io",
    files("raw/proof-2935-link-*.json", "raw/proof-4788-link-*.json"), files("out/link-26529710-26529805.json"), endpoints={"https://rpc.mevblocker.io": EP["execution"]["https://rpc.mevblocker.io"]}, block=B2)
res("mutation", "31 faults planted one at a time in bls381.py, each run against the outside vectors", "python3 scripts/mutate_bls.py . out/mutate_bls.json 4", files("scripts/bls381.py", "scripts/test_bls.py"), files("out/mutate_bls.json"), seed=41)
res("directed", "directed operands at the branches the vectors did not reach: keys moved by points of order 3, 11, 10177, signatures moved by a point of order 13 on the twist, sgn0 with a zero first coordinate",
    f"python3 scripts/directed_bls.py . out/blsjobs-{T1}.json out/directed_bls.json", files(f"out/blsjobs-{T1}.json"), files("out/directed_bls.json", "out/directed-blsjobs.json"), seed=4141)
man = {"unit": "ethereum-reference", "cycle": 41, "date": "2026-11-30", "workDir": "research/network-risk/cycles/041/ethereum-reference.work",
       "note": "Commands run from the work directory. raw/, dl/ and build/ stay on the machine that ran the cycle (.gitignore); their digests are below.",
       "prereg": files("prereg.json"), "endpoints": EP, "signedBlocks": [B1, B2], "specFiles": files("dl/specs/*"), "scripts": scripts, "results": R,
       "rawFiles": files("raw/*"), "tools": {"python": sys.version.split()[0], "go": "go1.24.7 linux/amd64", "gnark-crypto": "v0.19.2", "cast": "1.5.1"}}
json.dump(man, open("MANIFEST.json", "w"), indent=1); print(len(R), "results,", len(man["rawFiles"]), "raw files")
