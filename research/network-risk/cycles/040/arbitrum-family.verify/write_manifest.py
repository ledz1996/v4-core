"""Write MANIFEST.json for the verifier's directory: commands, seeds, endpoints with build strings,
blocks, and sha256 of every input and output file."""
import json, hashlib, os, sys
W = sys.argv[1]            # scratch directory that holds dl61/replay.wasm, r1/ and ethtests/
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()
def files(paths, base=""):
    return {p: sha(os.path.join(base, p)) for p in paths if os.path.exists(os.path.join(base, p))}
J = lambda p: json.load(open(p))
r2b = J("out/r2b_parent_proofs.json")
a = {c: J(f"out/r2c_assertion_{c}.json") for c in ("42161", "4663", "99901")}
r3 = {c: J(f"out/r3_{c}.json") for c in ("42161", "4663", "99901")}
rep = J("replication.json")
scripts = sorted(f for f in os.listdir(".") if f.endswith((".py", ".js")))
outs = sorted("out/" + f for f in os.listdir("out"))
big = {"$W/dl61/replay.wasm": sha(W + "/dl61/replay.wasm"), "$W/r1/replay_exports.wasm": sha(W + "/r1/replay_exports.wasm"),
       "$W/r1/vec.txt": sha(W + "/r1/vec.txt"), "$W/r1/exp.txt": sha(W + "/r1/exp.txt"), "$W/r1/got.txt": sha(W + "/r1/got.txt"),
       "$W/r1/vec8.txt": sha(W + "/r1/vec8.txt"), "$W/r1/exp8.txt": sha(W + "/r1/exp8.txt"),
       "$W/r1/lib_vec.txt": sha(W + "/r1/lib_vec.txt"), "$W/r1/lib_exp.txt": sha(W + "/r1/lib_exp.txt")}
eth = {"$W/ethtests/" + f: sha(W + "/ethtests/" + f) for f in sorted(os.listdir(W + "/ethtests")) if f.startswith("bc_")}
m = {
 "unit": "arbitrum-family", "role": "independent verifier", "cycle": 40, "date": "2026-11-30",
 "dir": "research/network-risk/cycles/040/arbitrum-family.verify",
 "note": "$W is any empty work directory. Large inputs and outputs are not stored here; each is named with its sha256 and the command that makes it again. Commands run from this directory.",
 "tools": {"python": "3.13.18", "node": "v22.23.5", "curl": "through the session proxy"},
 "buildStrings": rep["buildStrings"],
 "results": [
  {"id": "selftest", "command": "python3 vk.py", "seed": None, "endpoint": None, "outputs": [],
   "note": "own keccak against fixed vectors and the pysha3 package, own RLP and trie against the yellow paper example root"},
  {"id": "R2 rollup words by eth_call", "command": "python3 r2a.py", "seed": None,
   "endpoint": "https://rpc.mevblocker.io (Geth/v1.17.8-stable-a5790770/linux-amd64/go1.27.1), https://eth-mainnet.public.blastapi.io (reth/v2.10.0-f5192ac), https://public-eth.nownodes.io (Geth/v1.17.10-stable-1df30b18/linux-amd64/go1.27.3); HyperEVM https://rpc.hypurrscan.io, https://hyperliquid.drpc.org, https://rpc.hyperliquid.xyz/evm",
   "block": "Ethereum finalized 26528528, hash " + r2b["hash"] + "; HyperEVM latest near 52654134", "outputs": ["out/r2a_rollup_calls.json", "out/r2a.log"]},
  {"id": "R2 rollup slots by proof", "command": "python3 r2b.py", "seed": None,
   "endpoint": "scan https://eth-mainnet.public.blastapi.io; proofs https://rpc.mevblocker.io and https://public-eth.nownodes.io; header also https://eth.rpc.blxrbdn.com (Geth/v1.16.7-stable-d62ed61f/linux-amd64/go1.25.14)",
   "block": r2b["block"], "blockHash": r2b["hash"], "stateRoot": r2b["stateRoot"], "outputs": ["out/r2b_parent_proofs.json"]},
  {"id": "R2 assertion hash and L2 header", "command": "python3 r2c.py 42161 4663 99901", "seed": None,
   "endpoint": "parent as above; L2 https://arbitrum-one-rpc.publicnode.com, https://arb1.arbitrum.io/rpc, https://arbitrum.drpc.org, https://rpc.mainnet.chain.robinhood.com, https://rpc.elysium.kinetiq.xyz",
   "block": {c: {"parentLogBlock": a[c]["logBlock"], "l2Block": [v for v in a[c]["l2"].values() if isinstance(v, dict)][0]["number"], "l2BlockHash": a[c]["l2BlockHash"]} for c in a},
   "outputs": ["out/r2c_assertion_42161.json", "out/r2c_assertion_4663.json", "out/r2c_assertion_99901.json", "out/r2c_assertion_4663_newer_unfinalized.json"]},
  {"id": "R3 swap and storage tied to the confirmed block", "command": "python3 r3.py 42161; python3 r3.py 4663; python3 r3.py 99901; python3 r3b.py", "seed": None,
   "endpoint": "https://arb1.arbitrum.io/rpc, https://rpc.mainnet.chain.robinhood.com, https://rpc.elysium.kinetiq.xyz; swap block hash also on https://arbitrum-one-rpc.publicnode.com and https://arbitrum.drpc.org",
   "block": {c: {"confirmedBlock": r3[c]["confirmedBlock"], "confirmedHash": r3[c]["confirmedHash"], "swapBlock": r3[c]["swapBlock"], "swapTx": r3[c]["swapTx"]} for c in r3},
   "outputs": ["out/r3_42161.json", "out/r3_4663.json", "out/r3_99901.json", "out/r3b_4663_recent.json"]},
  {"id": "R2 and R3 harness faults", "command": "python3 r23_faults.py", "seed": 4004, "endpoint": "https://arbitrum-one-rpc.publicnode.com", "block": J("out/r23_faults.json")["block"], "blockHash": J("out/r23_faults.json")["hash"], "outputs": ["out/r23_faults.json"]},
  {"id": "R1 input", "command": "curl -sL -o $W/dl61/replay.wasm https://github.com/OffchainLabs/nitro/releases/download/consensus-v61/replay.wasm", "seed": None, "endpoint": "github.com release asset", "outputs": ["$W/dl61/replay.wasm"]},
  {"id": "R1 Go metadata and export copy", "command": "python3 gobin.py $W/dl61/replay.wasm out/r1_gometa.json && python3 r1_patch.py $W/dl61/replay.wasm out/r1_gometa.json $W/r1/replay_exports.wasm out/r1_map.json", "seed": None, "endpoint": None,
   "outputs": ["out/r1_gometa.json", "out/r1_map.json", "$W/r1/replay_exports.wasm"]},
  {"id": "R1 vectors under V8", "command": "python3 r1_vec.py 40040 $W/r1/vec.txt $W/r1/exp.txt && node r1_run.js $W/r1/replay_exports.wasm out/r1_map.json $W/r1/vec.txt $W/r1/got.txt && cmp $W/r1/exp.txt $W/r1/got.txt",
   "seed": 40040, "endpoint": None, "outputs": ["$W/r1/vec.txt", "$W/r1/exp.txt", "$W/r1/got.txt"]},
  {"id": "R1 Ethereum reference tests", "command": "node r1_ref.js $W/r1/replay_exports.wasm out/r1_map.json out/r1_reftests.json $W/ethtests/bc_*.json", "seed": None,
   "endpoint": "https://raw.githubusercontent.com/ethereum/legacytests/master/Cancun/BlockchainTests/GeneralStateTests/{VMTests/vmArithmeticTest,VMTests/vmBitwiseLogicOperation,stShift}/<name>.json, saved as $W/ethtests/bc_<name>.json and bc_st_<name>.json",
   "outputs": ["out/r1_reftests.json"]},
  {"id": "R1 second engine", "command": "python3 pywasm.py $W/dl61/replay.wasm out/r1_map.json $W/r1/vec.txt $W/r1/exp.txt 40 11 out/r1_second_engine.json", "seed": 40040, "endpoint": None, "outputs": ["out/r1_second_engine.json"]},
  {"id": "R1 planted faults", "command": "python3 r1_mut.py $W/r1/replay_exports.wasm out/r1_map.json 40041 out/r1_mutants.json 4 && awk 'NR%8==3' $W/r1/vec.txt > $W/r1/vec8.txt && awk 'NR%8==3' $W/r1/exp.txt > $W/r1/exp8.txt && python3 r1_mutdrive.py $W $W/r1/vec8.txt $W/r1/exp8.txt out/r1_mutants_result_sample8.json && MUTFILE=out/r1_mutants_surv.json python3 r1_mutdrive.py $W $W/r1/vec.txt $W/r1/exp.txt out/r1_mutants_surv_result.json",
   "seed": 40041, "endpoint": None, "outputs": ["out/r1_mutants.json", "out/r1_mutants_result_sample8.json", "out/r1_mutants_surv.json", "out/r1_mutants_surv_result.json"],
   "note": "out/r1_mutants_surv.json holds each survivor of the first run twice: once more on the full vectors, and once with the instruction replaced by unreachable to see whether it is executed. out/r1_mutants_surv2.json holds the 43 that still survived, rerun after r1_run.js and r1_mutrun.js gained the check of handler return values (result in out/r1_mutants_surv2_result.json); out/r1_mutants_summary.json is the tally. Each mutant runs in its own node process with a limit of 150 seconds."},
  {"id": "Step 3 faults in the researcher's comparison", "command": "python3 step3.py", "seed": 4003, "endpoint": None,
   "inputs": {"../arbitrum-family.work/dl/cv61/replay.wasm": "9d6d28c4810cfc220b5fdbc4a7a675ee333dc86a5e998a6380c1c62a59b260af", "../arbitrum-family.work/build/u256-compiler-go1.25.9.wasm": "3e4fa0f90e3677d6f77926dfb828b827d122072bc902bd7a0bb0c79c378c22ec", "../arbitrum-family.work/scripts/wasmdis.py": sha("../arbitrum-family.work/scripts/wasmdis.py")},
   "outputs": ["out/step3_faults.json"]},
  {"id": "R1 library test operands", "command": "curl -s -o $W/u256src/shared_test.go https://raw.githubusercontent.com/holiman/uint256/v1.3.2/shared_test.go && python3 r1_libtests.py $W/u256src/shared_test.go $W/r1/lib_vec.txt $W/r1/lib_exp.txt && node r1_run.js $W/r1/replay_exports.wasm out/r1_map.json $W/r1/lib_vec.txt $W/r1/lib_got.txt && cmp $W/r1/lib_exp.txt $W/r1/lib_got.txt",
   "seed": None, "endpoint": "raw.githubusercontent.com", "inputs": {"$W/u256src/shared_test.go": sha(W + "/u256src/shared_test.go")}, "outputs": ["$W/r1/lib_vec.txt", "$W/r1/lib_exp.txt"]},
  {"id": "Finding 1 reads", "command": "python3 extra_reads.py validators; python3 extra_reads.py confirm; python3 extra_reads.py period; python3 extra_reads.py cm; python3 extra_reads.py histcall", "seed": None,
   "endpoint": "https://rpc.hypurrscan.io, https://rpc.hyperliquid.xyz/evm, https://hyperliquid.drpc.org (HyperEVM); https://rpc.mevblocker.io, https://eth-mainnet.public.blastapi.io (Ethereum)",
   "block": "latest at 2026-11-30 about 14:40 UTC; HyperEVM blocks 48956737 to 52655353 for logs",
   "outputs": ["out/f1_validators.json", "out/f1_elysium_confirm.json", "out/f1_elysium_confirm_period_history.json", "out/f1_elysium_confirm_period_change.json", "out/f1_elysium_owner_safe.json", "out/f1_challenge_manager_calls.json", "out/hyperevm_historical_call.json"]},
  {"id": "Finding 0 reads", "command": "python3 extra_reads.py startlines $W/dl61/replay.wasm; node wasi_run.js ../arbitrum-family.work/build/issue82839-go1.25.9.wasm", "seed": None,
   "endpoint": "https://raw.githubusercontent.com/OffchainLabs/nitro/v3.12.4/Dockerfile, https://sum.golang.org/lookup/github.com/holiman/uint256@v1.3.2, https://raw.githubusercontent.com/OffchainLabs/go-ethereum/f1c5f02/core/vm/{instructions.go,stack.go}",
   "outputs": ["out/f0_startlines.json"]},
  {"id": "Comparison with the researcher's assertions", "command": "python3 extra_reads.py compare", "seed": None, "endpoint": "https://rpc.mevblocker.io, https://rpc.hypurrscan.io, L2 endpoints as above", "outputs": ["out/compare_researcher_assertions.json"]},
 ],
 "sha256": {"scripts": files(scripts), "outputs": files(outs), "large": big, "ethereumReferenceTests": eth, "replication.json": sha("replication.json")},
}
json.dump(m, open("MANIFEST.json", "w"), indent=1)
print("MANIFEST written:", len(m["results"]), "results,", len(m["sha256"]["scripts"]), "scripts,", len(m["sha256"]["outputs"]), "outputs,", len(eth), "reference test files")
