import json, hashlib, os, sys
V = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = os.path.join(os.path.dirname(V), "theme-producer-evidence-substitutes.work")
C33 = os.path.join(os.path.dirname(os.path.dirname(V)), "033", "theme-closed-producer-operand-census.work")
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def files(*rel, base=V):
    o = {}
    for r in rel:
        p = os.path.join(base, r)
        if os.path.isdir(p):
            for dp, _, fs in os.walk(p):
                for f in sorted(fs):
                    q = os.path.join(dp, f); o[os.path.relpath(q, base)] = sha(q)
        elif os.path.exists(p): o[r] = sha(p)
        else: o[r] = "missing"
    return o
ver = json.load(open(os.path.join(V, "raw", "versions-verify.json")))
ep = lambda k: "%s (%s)" % (ver[k]["url"], ver[k].get("clientVersion"))
ely = json.load(open(os.path.join(V, "out", "donate-proof-99901.json")))
arc = json.load(open(os.path.join(V, "out", "donate-proof-5042.json")))
elyblocks = "; ".join("%d %s" % (c["block"], c["after"]["blockHash"]) for c in ely["cases"] if c["block"] in (13801813, 13797429))
arcblocks = "; ".join("donate block %d proven at %d %s" % (c["donateBlock"], c["blockR"], c["blockHashR"]) for c in arc["cases"])
vp = [l.strip() for l in open(os.path.join(V, "out", "valplant", "summary.txt"))]
m = {"unit": "theme-producer-evidence-substitutes", "role": "verifier", "written": "2026-11-30", "workDir": "research/network-risk/cycles/040/theme-producer-evidence-substitutes.verify",
 "prereg": {"replication.json": sha(os.path.join(V, "replication.json"))},
 "notes": ["Build strings read at the end of the work are in raw/versions-verify.json. Elysium, MegaETH, Arc and Ethereum report the strings the unit recorded: build unchanged, no rerun owed.",
           "Nothing outside this directory and the verdicts file was written. No transaction was sent and no contract was written.",
           "A first Donate log scan on https://elysium.drpc.org was stopped: that endpoint refuses ranges over 100 blocks. A full-range query on the official Elysium endpoint was refused with more than 10,000 logs; the newest 20,000 blocks were used.",
           "The validator binaries are the unit's (plant build) and cycle 33's (census build); neither was rebuilt here."],
 "results": [
  {"id": "R1-R2-go-model", "command": "cd src/gomodel && go build -o ../../out/gomodel . && cd ../.. && ./out/gomodel > out/canary-go.json", "seed": "math/rand 40 (self test), 4040 (word sweep)", "endpoint": None, "block": None,
   "inputs": files("src/gomodel/model.go", "src/gomodel/main.go", "src/gomodel/go.mod"), "outputs": files("out/canary-go.json"), "note": "go1.24; the binary out/gomodel is not hashed because it embeds build paths"},
  {"id": "R1-variants-route1", "command": "sed -e 's/const rem = 2000n/const rem = (1n << 127n) - 1n/' <unit>/scripts/canary.js > out/canary-maxinput.js && node out/canary-maxinput.js > out/canary-maxinput-route1.json ; the same with -e 's/FEE = 3000n/FEE = 0n/' into out/canary-fee0-maxinput.js and out/canary-fee0-maxinput-route1.json", "seed": None, "endpoint": None, "block": None,
   "inputs": files("scripts/canary.js", base=W), "outputs": files("out/canary-maxinput.js", "out/canary-maxinput-route1.json", "out/canary-fee0-maxinput.js", "out/canary-fee0-maxinput-route1.json")},
  {"id": "R3-code-and-topic", "command": "python3 (inline, src/rpc.py) eth_getCode 0x000000000004444c5dc75cB358380D2e3dE08A90 latest ; linear sweep for PUSH32 before LOG3 ; out/goproof selftest", "seed": None, "endpoint": ep("ethereum"), "block": "latest at fetch; head later read %d %s" % (ver["ethereum"]["block"], ver["ethereum"]["hash"]),
   "inputs": files("src/rpc.py", "src/goproof/main.go"), "outputs": files("raw/eth-poolmanager-code.hex"), "note": "code sha256 3316c7b1c67095ef6fc9b7e62fc754ad1e46e1c9119564ea4f5615a252af893e; selftest printed true true and the Donate topic 29ef05ca...56cb"},
  {"id": "R3-elysium-logs", "command": "python3 (inline) eth_getLogs Donate topic, PoolManager 0xE2e105d3F7209A9DA11f83cCf3E7398a753823F1, newest 20,000 blocks", "seed": None, "endpoint": ep("elysium"), "block": "head 13801915 at the query",
   "inputs": {}, "outputs": files("raw/elysium-donate-logs-official.json")},
  {"id": "R3-elysium-proofs", "command": "python3 src/donate_proof.py elysium https://rpc.elysium.kinetiq.xyz https://elysium.drpc.org 0xE2e105d3F7209A9DA11f83cCf3E7398a753823F1 raw/elysium-donate-logs-official.json out/donate-proof-99901.json 14", "seed": None,
   "endpoint": ep("elysium") + " ; second provider " + ep("elysium-drpc"), "block": elyblocks, "inputs": files("src/donate_proof.py", "raw/elysium-donate-logs-official.json"), "outputs": files("out/donate-proof-99901.json")},
  {"id": "R3-elysium-anchor", "command": "python3 research/network-risk/tools/opdiff/anchor.py selftest ; python3 research/network-risk/tools/opdiff/anchor.py verify https://rpc.elysium.kinetiq.xyz 0xE2e105d3F7209A9DA11f83cCf3E7398a753823F1 13801813 <slot+1> <slot+3> --second https://elysium.drpc.org > out/anchor-99901-13801813.json", "seed": None,
   "endpoint": ep("elysium") + " ; second provider " + ep("elysium-drpc"), "block": "13801813 0x437f462b6bc3e91cfe87bb1cfcdc3af3920376dbf6b182d3ff025a82a6a39bb2", "inputs": {}, "outputs": files("out/anchor-99901-13801813.json"), "note": "selftest OK; slot base 0x19161f3e4676ea6ca1c5dfda57a1d322fb132b7e25bca835832622a104be0584"},
  {"id": "R3-arc-proofs", "command": "python3 src/arc_latest_proof.py out/donate-proof-5042.json https://5042.rpc.thirdweb.com", "seed": None, "endpoint": ep("arc") + " for headers, logs and eth_getStorageAt ; " + ep("arc-thirdweb") + " for eth_getProof at latest",
   "block": arcblocks, "inputs": files("src/arc_latest_proof.py", "src/donate_proof.py"), "outputs": files("out/donate-proof-5042.json"), "note": "https://arc.drpc.org and thirdweb refuse proofs for the Donate blocks themselves (no state, proof window); src/arc_proof.py is the first attempt and produced no output"},
  {"id": "step3-classify-plants", "command": "python3 src/plant_harness.py <unit work dir> <this dir>", "seed": None, "endpoint": None, "block": None,
   "inputs": dict(files("src/plant_harness.py"), **files("scripts/classify.py", "scripts/litsites.py", "scripts/litsites2.js", "out/mega-sites.json", "out/mega-js.jsonl", base=W)),
   "outputs": files("out/plant-harness.json", "out/plant-control.json", "out/plant-A.json", "out/plant-B.json", "out/plantB-js-one.jsonl")},
  {"id": "step3-validator-plants", "command": "PLANT_SITE=<addr:pc> PLANT_OUT=<dir>/planted.txt PLANT_MODE=<bit0|zero|ones> CENSUS_OUT=/dev/null <unit>/build/target/release/stateless-validator --data-dir <dir>/data --genesis-file <cycle 33>/build/sv-census/test_data/mainnet/genesis.json --rpc-endpoint https://mainnet.megaeth.com/rpc --witness-endpoint https://mainnet.megaeth.com/rpc --block-list <dir>/blocks.txt --block-list-output-dir <dir> (one directory per run under out/valplant, lines in out/valplant/summary.txt)",
   "seed": "random.Random(4040).sample of 8 blocks from <unit>/raw/mega-pm-new.blocks.txt, plus blocks 33234996, 33234995 and 18189931", "endpoint": ep("megaeth"), "block": "per run in out/valplant/<name>/results.jsonl",
   "inputs": dict(files("build/target/release/stateless-validator", "raw/mega-pm-new.blocks.txt", base=W)), "outputs": files("out/valplant"), "summary": vp},
  {"id": "step4-inherited-census-sample", "command": "CENSUS_OUT=out/inherit-sample/census.txt <cycle 33>/build/target/release/stateless-validator (same arguments) --block-list out/inherit-sample/blocks.txt ; zcat <cycle 33>/runs/{pm911,pmrest,newest20k}/census.txt.gz | grep -E '^(<blocks>) ' ; inline multiset comparison",
   "seed": "random.Random(4040): 4 blocks of pm911, 6 of pmrest, 4 of newest20k", "endpoint": ep("megaeth"), "block": "14 blocks, hashes in out/inherit-sample/results.jsonl",
   "inputs": dict(files("build/target/release/stateless-validator", base=C33)), "outputs": files("out/inherit-sample")},
  {"id": "step4-mega-donate-logs", "command": "python3 (inline) eth_getLogs topics [[Donate, Swap]] on the PoolManager, 263 ranges of 100,000 blocks from 7,009,653", "seed": None, "endpoint": ep("megaeth-globalstake"),
   "block": "head 33259111 0x7c0604f1239c463ebc344d8129a63a197ed0660b97523abaa3ab627a58f18df5", "inputs": {}, "outputs": files("out/mega-donate-logs-second-provider.json")},
  {"id": "step4-mulmod-sites-ethereum", "command": "python3 (inline) linear sweep of raw/eth-poolmanager-code.hex listing every 0x09 opcode and the instructions before it back to the block start", "seed": None, "endpoint": ep("ethereum"), "block": "code fetched at latest", "inputs": files("raw/eth-poolmanager-code.hex"), "outputs": {}, "note": "13 MULMOD at pcs 20958 22316 22378 22445 22513 22585 22639 22721 22763 22892 22921 23094 23678"},
  {"id": "verdicts", "command": "python3 src/gen_verdicts.py ; python3 research/network-risk/tools/validate.py verdicts research/network-risk/cycles/040/theme-producer-evidence-substitutes.verdicts.json", "seed": None, "endpoint": None, "block": None,
   "inputs": files("src/gen_verdicts.py"), "outputs": files("theme-producer-evidence-substitutes.verdicts.json", base=os.path.dirname(V)), "note": "validate.py printed OK"},
  {"id": "versions", "command": "python3 (inline) web3_clientVersion and eth_getBlockByNumber latest on the seven endpoints used", "seed": None, "endpoint": "strings in the output file", "block": "in the output file", "inputs": {}, "outputs": files("raw/versions-verify.json")}
 ]}
json.dump(m, open(os.path.join(V, "MANIFEST.json"), "w"), indent=1)
print(len(m["results"]), "entries;", sum(len(r["outputs"]) for r in m["results"]), "output files hashed")
