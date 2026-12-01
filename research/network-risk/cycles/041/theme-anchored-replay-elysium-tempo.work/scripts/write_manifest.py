"""Write ../MANIFEST.json: commands, seeds, endpoints with build strings, block numbers and hashes, sha256 of inputs and outputs."""
import json, os, glob, hashlib
W = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def rel(p): return os.path.relpath(p, W)
files = {rel(p): sha(p) for p in sorted(glob.glob(os.path.join(W, "**", "*"), recursive=True)) if os.path.isfile(p) and "__pycache__" not in p}
blocks = {}
for p in sorted(glob.glob(os.path.join(W, "raw/4217/[0-9]*.json"))) + sorted(glob.glob(os.path.join(W, "raw/99901-fees/*.json"))):
    c = json.load(open(p)); blocks[rel(p)] = {"chainId": c["chainId"], "pre": [c["pre"]["block"], c["pre"]["header"]["hash"], c["pre"]["header"]["stateRoot"]],
                                             "post": [c["post"]["block"], c["post"]["header"]["hash"], c["post"]["header"]["stateRoot"]], "clients": c.get("clients")}
M = {"unit": "theme-anchored-replay-elysium-tempo", "cycle": 41, "workDir": "research/network-risk/cycles/041/theme-anchored-replay-elysium-tempo.work",
 "copiedFrom": {"scripts/capture.py, verify.py, sevm.py, mpt.py, engine2.py, faults.py": "cycles/040/established-l1.work (sha256 equal at copy, see notes)",
                "scripts/model/model.py, replay.py, vlib.py": "cycles/040/established-l1.verify", "scripts/arb/lib.py, mpt.py": "cycles/040/arbitrum-family.work/scripts"},
 "changes": ["verify.py: paths one level deeper; Tempo header layout (cid 4217) and London layout for cid 99901 in header_hash; KEEP_TRANSIENT switch; per transaction wideMulmodPcs and coldPmReads",
             "sevm.py: wide_sites counter for MULMOD with a wide product; nsstore, sstore_seq and drop_sstore for the dropped-write fault",
             "capture.py: CFG entry for 4217; raw and out paths one level up",
             "model/replay.py: CFG entry for 4217; output paths; model/model.py: SRC path depth",
             "arb/lib.py: paths; faults.py copied but not used (faults041.py replaces it)"],
 "endpoints": {"https://rpc.elysium.kinetiq.xyz": "nitro/vlocal+unknown-unknown/linux-amd64/go1.25.12 (same before and after every batch)",
               "https://rpc.mainnet.tempo.xyz": "tempo/v1.19.2-c0c9372/x86_64-unknown-linux-gnu", "https://rpc.tempo.xyz": "tempo/v1.19.2-c0c9372/x86_64-unknown-linux-gnu",
               "https://tempo-mainnet.drpc.org": "Geth/v10.0.0/drpc (proxy string)", "https://rpc.hyperliquid.xyz/evm": "hyperliquid evm Mainnet",
               "https://hyperliquid.drpc.org": "Geth/v10.0.0/drpc", "https://rpc.hypurrscan.io": "hyperliquid evm Mainnet", "local anvil": "anvil 1.5.1-stable b0a9dd9c"},
 "seeds": {"ely_select.py": 41041, "ely_exactout.py": 41043},
 "results": [
  {"result": "endpoint capabilities", "command": "python3 scripts/probe.py", "output": "out/probe.json"},
  {"result": "Elysium logs and targets", "command": "python3 scripts/ely_select.py (raw/ely_logs.json from eth_getLogs over 3,000 blocks)", "output": "out/ely_targets.json"},
  {"result": "Elysium replays", "command": "FEES=1 python3 scripts/ely_replay.py <block> 8602 (scripts/ely_batch_fees.sh); plain variant scripts/ely_batch.sh", "output": "raw/99901-fees/*.json, raw/99901/*.json"},
  {"result": "Elysium checks", "command": "KEEPV=raw/99901-v python3 scripts/ely_check.py raw/99901-fees/<block>.json", "output": "out/ely_check_final.jsonl (plain run: out/ely_check.jsonl)"},
  {"result": "Elysium second interpreter", "command": "verify.verify(raw/99901-v/<block>.json, engine='pyevm')", "output": "out/ely_pyevm.jsonl"},
  {"result": "Elysium environment opcodes", "command": "FEES=1 ENVOPS=1 python3 scripts/ely_replay.py 14152703 8603", "output": "raw/99901-fees-envops/14152703.json"},
  {"result": "Elysium tie to HyperEVM", "command": "python3 scripts/arb/tie.py", "output": "raw/tie-99901.json"},
  {"result": "Elysium exact-output search", "command": "python3 scripts/ely_exactout.py 900", "output": "out/ely_exactout.json"},
  {"result": "Tempo captures", "command": "python3 scripts/tempo_scan.py 8 900; scripts/tip20_loop.sh 14; scripts/model_loop.sh 14", "output": "raw/4217/*.json, raw/4217/tip20_*.json, out/model/4217-c41.json"},
  {"result": "Tempo checks", "command": "python3 scripts/verify.py raw/4217/<block>.json ...; verify.verify(..., engine='pyevm')", "output": "out/verify_4217.jsonl, out/verify_4217_pyevm.jsonl"},
  {"result": "fault harness", "command": "python3 scripts/faults041.py out/faults_<net>.json <captures>; python3 scripts/drops_explain.py", "output": "out/faults_elysium.json, out/faults_tempo.json, out/drops_*.json"},
  {"result": "finalized tags", "command": "eth_getBlockByNumber finalized/safe/latest", "output": "out/finalized_tags.json"},
  {"result": "summary and research file", "command": "python3 scripts/summarize.py; python3 scripts/write_research.py; python3 research/network-risk/tools/validate.py research <file>", "output": "out/summary.json"}],
 "blocks": blocks, "sha256": files}
json.dump(M, open(os.path.join(W, "MANIFEST.json"), "w"), indent=1); print(len(files), len(blocks))
