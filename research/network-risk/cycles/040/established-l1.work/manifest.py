"""Write MANIFEST.json: for each result the command, seed, endpoints with the build strings they reported, block numbers
and hashes, and the sha256 of every input and output file."""
import json, os, glob, hashlib, time
HERE = os.path.dirname(os.path.abspath(__file__))
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def rel(p): return os.path.relpath(p, HERE)
def files(pats): return {rel(p): sha(p) for pat in pats for p in sorted(glob.glob(os.path.join(HERE, pat)))}
man = {"unit": "established-l1", "cycle": 40, "writtenAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "workDir": "research/network-risk/cycles/040/established-l1.work",
       "python": "python3 (standard library, safe-pysha3 1.0.7 for keccak in mpt.py and sevm.py)",
       "code": files(["*.py"]), "sharedTools": {}, "results": []}
T = os.path.join(HERE, "..", "..", "..", "tools", "opdiff")
for n in ("anchor.py", "pyevm.py", "evm.py", "battery.py", "targeted.py"): man["sharedTools"]["research/network-risk/tools/opdiff/" + n] = sha(os.path.join(T, n))
man["sharedTools"]["research/network-risk/build/PoolManager.json"] = sha(os.path.join(HERE, "..", "..", "..", "build", "PoolManager.json"))
probe = {}
for p in glob.glob(os.path.join(HERE, "out", "probe_*.json")):
    for r in json.load(open(p)): probe[r["rpc"]] = r.get("client")
man["endpointBuilds"] = probe
for c in (137, 56, 43114):
    caps = []
    vres = {}
    vp = os.path.join(HERE, "out", f"verify_{c}.jsonl")
    if os.path.exists(vp):
        for l in open(vp):
            d = json.loads(l); vres[d["file"]] = d
    for p in sorted(glob.glob(os.path.join(HERE, "raw", str(c), "*.json"))):
        cap = json.load(open(p)); v = vres.get(rel(p), {})
        caps.append({"file": rel(p), "sha256": sha(p), "range": [cap["start"], cap["end"]],
                     "preRootHeader": {"number": int(cap["pre"]["header"]["number"], 16), "hash": cap["pre"]["header"]["hash"], "stateRoot": cap["pre"]["header"]["stateRoot"]},
                     "postRootHeader": {"number": int(cap["post"]["header"]["number"], 16), "hash": cap["post"]["header"]["hash"], "stateRoot": cap["post"]["header"]["stateRoot"]},
                     "endpoints": {"proofPre": cap["pre"]["rpc"], "proofPost": cap["post"]["rpc"], "header": cap["pre"]["headerRpc"], "header2": cap["pre"]["header2Rpc"],
                                   "trace": sorted({b["traceRpc"] for b in cap["blocks"] if b["traceRpc"]}), "prestateIndex": sorted({b["prestateRpc"] for b in cap["blocks"]})},
                     "builds": cap.get("clients", {}), "closed": v.get("ok")})
    man["results"].append({"result": f"anchored replay, chain {c}",
        "commands": ([f"python3 capture.py live {c} <minutes> <maxBlocks>   (MINSCORE=12, 30 or 1000 in the environment for the targeted sessions)"] if c != 43114 else
                     ["python3 capture.py range 43114 101756500 101796400 70", "python3 targets43114.py   (blocks listed in out/avax_targets.json)"]) + [f"python3 summ.py +{c}", "python3 report.py"],
        "seed": "none: live captures take blocks as they are mined; the Avalanche ranges are chosen by the scoring rule in capture.py and by out/avax_targets.json",
        "captures": caps, "outputs": files([f"out/verify_{c}.jsonl", f"out/live_{c}.log", f"out/range_{c}.log"])})
man["results"] += [
 {"result": "transactions roots and Avalanche ancestry", "commands": ["python3 txroot.py 43114", "python3 txroot.py 137", "python3 txroot.py 56", "python3 chainlink.py", "python3 canonical.py"], "seed": "none",
  "endpoints": {"56": "https://bsc-rpc.publicnode.com", "137": "https://polygon-bor-rpc.publicnode.com", "43114": ["https://api.avax.network/ext/bc/C/rpc", "https://avalanche-c-chain-rpc.publicnode.com"]},
  "inputs": "every capture above", "outputs": files(["out/txroot_*.json", "out/txroot_*.log", "out/chainlink_43114.json", "out/canonical.json"])},
 {"result": "second interpreter cross-check", "commands": ["python3 crosscheck.py"], "seed": "none", "inputs": "every closed capture above", "outputs": files(["out/crosscheck.json", "out/crosscheck_cache.json", "out/crosscheck.log"])},
 {"result": "planted faults", "commands": ["python3 faults.py random 400", "python3 faults.py random 400 lsb", "python3 faults.py systematic"], "seed": "40 (random.Random(40) in faults.py)",
  "inputs": "every capture closed at the time of the run", "outputs": files(["out/faults_*.json", "out/faults_*.log"])},
 {"result": "Ethereum reference tests against mpt.py and sevm.py", "commands": ["python3 mpt.py", "python3 trietests.py", "python3 reftests.py"], "seed": "40 in mpt.selftest",
  "inputs": files(["dl/*.json", "dl/vm/*.json"]), "sources": ["https://raw.githubusercontent.com/ethereum/tests/develop/TrieTests/", "https://raw.githubusercontent.com/ethereum/tests/develop/RLPTests/rlptest.json", "https://raw.githubusercontent.com/ethereum/tests/v14.1/BlockchainTests/GeneralStateTests/"],
  "outputs": files(["out/reftests.json"])},
 {"result": "client builds written by block producers (H2)", "commands": ["python3 hdrscan.py 56 6000", "python3 hdrscan.py 137 4000", "python3 avaxval.py"], "seed": "none",
  "endpoints": {"56": "https://bsc-rpc.publicnode.com", "137": "https://polygon-bor-rpc.publicnode.com", "43114": ["https://api.avax.network/ext/info", "https://api.avax.network/ext/bc/P", "https://glacier-api.avax.network/v1/networks/mainnet/validators"]},
  "outputs": files(["out/hdrscan_*.json", "out/hdrscan_*.log", "out/avaxval.json", "out/bsc_validators.json"])},
 {"result": "vector battery on the changed Polygon build", "commands": ["python3 ../../../tools/opdiff/battery.py out/battery_137.json 137", "python3 ../../../tools/opdiff/targeted.py out/targeted_137.json 137"],
  "seed": "fixed inside battery.py and targeted.py", "endpoint": "https://polygon-bor-rpc.publicnode.com", "outputs": files(["out/battery_137.*", "out/targeted_137.*"])},
 {"result": "endpoint probes and shared anchor tool", "commands": ["python3 probe.py 137", "python3 probe.py 56", "python3 probe.py 43114", "python3 probe2.py <chain> <urls>", "python3 ../../../tools/opdiff/anchor.py selftest", "python3 ../../../tools/opdiff/anchor.py verify <rpc> <PoolManager> latest 0x0 0x3 --second <rpc2>"],
  "seed": "none", "outputs": files(["out/probe*", "out/anchor_cli_*", "out/emptyproof_*", "out/rare_*.json", "out/avax_*.json", "out/report.json"])},
 {"result": "client source read", "inputs": files(["dl/*.go"]), "sources": ["https://raw.githubusercontent.com/bnb-chain/bsc/v1.8.2/", "https://raw.githubusercontent.com/0xPolygon/bor/v2.11.2/", "https://raw.githubusercontent.com/ava-labs/avalanchego/v1.15.3/"]},
]
json.dump(man, open(os.path.join(HERE, "MANIFEST.json"), "w"), indent=1)
print("MANIFEST.json written:", sum(len(r.get("captures", [])) for r in man["results"]), "captures")
