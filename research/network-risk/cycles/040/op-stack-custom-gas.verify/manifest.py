"""Write MANIFEST.json for the verification of unit op-stack-custom-gas, cycle 040.
For each result: the exact command, the seed, the endpoints with the build strings they reported, block numbers and
hashes, and the sha256 of every input and output file. Usage: python3 manifest.py (from this directory)."""
import json, os, hashlib, glob
HERE = os.path.dirname(os.path.abspath(__file__)); O = os.path.join(HERE, "out")
REPO = "/home/user/v4-core"
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def files(*names):
    out = {}
    for n in names:
        p = n if os.path.isabs(n) else os.path.join(HERE, n)
        out[os.path.relpath(p, REPO)] = sha(p) if os.path.exists(p) else "missing"
    return out
def J(n): return json.load(open(os.path.join(O, n)))
def blocks_of(n):
    return {str(b["block"]): b["hash"] for b in J(n)["blocks"]}
def ties_of(*ns):
    return [{"N": t["N"], "hashN": t.get("hashN"), "gameBlock": t["G"], "game": t["gameProxy"], "rootClaim": t.get("rootClaim()"), "links": t.get("chainLinks"), "skipped": t.get("skipped")} for n in ns for t in J(n)["ties"]]
x3 = J("r3_xlayer.json")
builds = {
 "celo": J("r1_all69.json")["builds"],
 "xlayer": x3["builds"],
 "ethereum": {"https://ethereum-rpc.publicnode.com": "reth/v2.11.0-b9abbcc/x86_64-unknown-linux-gnu", "https://eth.drpc.org": "Geth/v10.0.0/drpc (a gateway string; the backend build is not reported)",
              "https://mainnet.gateway.tenderly.co": "Tenderly/1.0"},
 "note": "build unchanged, no rerun owed: forno.celo.org reports reth/v2.2.0-74cc8bb and rpc.xlayer.tech reports reth/v2.3.0-f60420a xlayer/v0.0.7, the strings last recorded. The dRPC endpoints report a gateway string, so the client behind them is not known."}
scripts = ["vlib.py", "r1_scan.py", "r1_scan2.py", "r12.py", "r3_xlayer.py", "l1q.py", "l1tie.py", "x_descend.py", "fault_test.py", "selftest_faults.py", "build_verdicts.py", "manifest.py"]
W = "cycles/040/op-stack-custom-gas.work"
results = [
 {"id": "replication.json", "command": "written by hand before any replication ran and before the unit's work directory or any result text was opened", "seed": None, "outputs": files("replication.json")},
 {"id": "primitives against outside tests", "command": "python3 -c 'import vlib' with the seven cases of TrieTests/trieanyorder.json (inline snippet recorded in out/trie_outside_tests.json)", "seed": None,
  "inputs": {"https://raw.githubusercontent.com/ethereum/tests/develop/TrieTests/trieanyorder.json": "92404d5c2076524e62f02e9657a684aa0561067d49f3b489b78b5033c6fc3e2d"},
  "result": "7 of 7 trie roots equal; keccak256 of the empty string and the empty trie root equal the published constants", "outputs": files("out/trie_outside_tests.json")},
 {"id": "R1 discovery, blocks 83,000,000 to 84,146,000", "command": "python3 r1_scan.py https://rpc.ankr.com/celo 83000000 84146000 out/r1_scan_ankr.json", "seed": None, "endpoint": "https://rpc.ankr.com/celo reth/v2.2.0-74cc8bb",
  "outputs": files("out/r1_scan_ankr.json", "out/r1_scan.log")},
 {"id": "R1 discovery, blocks 72,000,000 to 82,999,999", "command": "python3 r1_scan.py https://rpc.ankr.com/celo 72000000 82999999 out/r1_scan_ankr_old.json (started before the unit's work directory was opened)", "seed": None,
  "endpoint": "https://rpc.ankr.com/celo reth/v2.2.0-74cc8bb", "outputs": files("out/r1_scan_ankr_old.json", "out/r1_scan_old.log")},
 {"id": "R1 discovery, blocks 43,985,163 to 71,999,999", "command": "python3 r1_scan2.py https://rpc.ankr.com/celo 1000 https://celo-rpc.publicnode.com 43985163 71999999 out/r1_scan_early.json", "seed": None,
  "endpoint": "logs https://rpc.ankr.com/celo, transaction types https://celo-rpc.publicnode.com, both reth/v2.2.0-74cc8bb", "outputs": files("out/r1_scan_early.json", "out/r1_scan_early.log")},
 {"id": "R1 and R2, the five blocks named in the check text", "command": "python3 r12.py out/r12_named.json 83295215 83195653 82990491 82990496 82990501", "seed": None,
  "endpoint": "headers and proofs https://celo.drpc.org; receipts https://celo-rpc.publicnode.com; hash also from https://rpc.ankr.com/celo and https://forno.celo.org", "blocks": blocks_of("r12_named.json"), "outputs": files("out/r12_named.json")},
 {"id": "R1, all 69 fee currency blocks from block 72,000,000", "command": "R2=0 python3 r12.py out/r1_all69.json <69 block numbers: the union of out/r1_scan_ankr_old.json and out/r1_scan_ankr.json>", "seed": None,
  "endpoint": "headers https://celo.drpc.org; receipts https://celo-rpc.publicnode.com", "blocks": blocks_of("r1_all69.json"), "outputs": files("out/r1_all69.json", "out/r1_all69.log", "out/r1_all64.json", "out/r1_all64.log")},
 {"id": "R1, the 67 fee currency blocks below block 72,000,000", "command": "R2=0 python3 r12.py out/r1_early_blocks.json <67 block numbers from out/r1_scan_early.json>", "seed": None,
  "endpoint": "headers https://celo.drpc.org; receipts https://celo-rpc.publicnode.com", "blocks": blocks_of("r1_early_blocks.json"), "outputs": files("out/r1_early_blocks.json", "out/r1_early_blocks.log")},
 {"id": "tie of Celo blocks to rootClaims on Ethereum", "command": "python3 l1tie.py out/l1tie_a.json 83295215; python3 l1tie.py out/l1tie_b.json 83195653 82990491 82990496 82990501; python3 l1tie.py out/l1tie_c.json 72028108 72050299 72054122 72054160 72054208; python3 l1tie.py out/l1tie_early_raw.json <67 early blocks> (stopped when the verdicts were written; the file holds the ties finished by then)",
  "seed": None, "endpoint": "Ethereum https://ethereum-rpc.publicnode.com and https://eth.drpc.org; Celo https://celo.drpc.org (game block header and message passer proof), https://celo-rpc.publicnode.com and https://rpc.ankr.com/celo (walked headers)",
  "l1Blocks": {n: {"number": J(n)["l1Block"], "hash": J(n)["l1Hash"]} for n in ("l1tie_a.json", "l1tie_b.json", "l1tie_c.json") + (("l1tie_early_raw.json",) if os.path.exists(os.path.join(O, "l1tie_early_raw.json")) else ())},
  "ties": ties_of("l1tie_a.json", "l1tie_b.json", "l1tie_c.json", *(["l1tie_early_raw.json"] if os.path.exists(os.path.join(O, "l1tie_early_raw.json")) else [])),
  "outputs": files("out/l1tie_a.json", "out/l1tie_b.json", "out/l1tie_b.log", "out/l1tie_c.json", "out/l1tie_c.log", "out/l1tie_early_raw.json", "out/l1tie_early.log")},
 {"id": "R3, X Layer PoolManager identity by proof", "command": "python3 r3_xlayer.py https://xlayer.drpc.org https://rpc.xlayer.tech https://xlayerrpc.okx.com out/r3_xlayer.json", "seed": None,
  "endpoint": x3["builds"], "blocks": {str(x3["block"]): x3["headerHashRecomputed"]}, "inputs": files(os.path.join(REPO, "out/PoolManager.sol/PoolManager.json")), "outputs": files("out/r3_xlayer.json")},
 {"id": "X Layer, descent of the proven header from a block posted to Ethereum", "command": "python3 x_descend.py out/x_descend.json", "seed": None,
  "endpoint": "Ethereum https://ethereum-rpc.publicnode.com and https://eth.drpc.org; X Layer https://rpc.xlayer.tech (fallback https://xlayer.drpc.org)",
  "blocks": {"ethereum " + str(J("x_descend.json")["l1Block"]): J("x_descend.json")["l1Hash"], "xlayer game block": J("x_descend.json")["gameBlock"], "xlayer proven block": J("x_descend.json")["provenBlock"]}, "outputs": files("out/x_descend.json")},
 {"id": "Celo PoolManager identity by proof", "command": "inline python with vlib (eth_getProof on https://celo.drpc.org at head minus 30, and at game block 83,295,508 taken from out/l1tie_a.json)", "seed": None,
  "blocks": {str(J("celo_pm_identity.json")["block"]): J("celo_pm_identity.json")["hash"], str(J("celo_pm_identity_l1tied.json")["block"]): J("celo_pm_identity_l1tied.json")["hash"]},
  "outputs": files("out/celo_pm_identity.json", "out/celo_pm_identity_l1tied.json")},
 {"id": "finding 0, Ethereum reads and simulations for X Layer", "command": "inline python with l1q.one(...) at Ethereum block 26,528,587 for the portal, factory, game implementation, access manager and registry; eth_call simulations saved by the same snippets", "seed": None,
  "endpoint": "https://ethereum-rpc.publicnode.com and https://eth.drpc.org; eth_getLogs from https://mainnet.gateway.tenderly.co",
  "blocks": {"26528587": "0x69db11c48f0dcd68ed78281163d443eeddd9b13ec89e04f0c8a02761e473e194", str(J("xlayer_create_sim.json")["l1Block"]): J("xlayer_create_sim.json")["l1Hash"], str(J("xlayer_l1_extra.json")["l1Block"]): J("xlayer_l1_extra.json")["l1Hash"]},
  "outputs": files("out/xlayer_challenge_sim.json", "out/xlayer_create_sim.json", "out/xlayer_l1_extra.json", "out/xlayer_accessmanager_logs.json")},
 {"id": "grade audit, Celo dispute game reads", "command": "inline python with l1q.one(...); eth_getLogs of 0x2c4e8f333224139193790fb27fc99b926061d889 from https://mainnet.gateway.tenderly.co", "seed": None,
  "blocks": {str(J("celo_l1_audit.json")["l1Block"]): J("celo_l1_audit.json")["l1Hash"]}, "outputs": files("out/celo_l1_audit.json", "out/celo_accessmanager_logs.json")},
 {"id": "planted fault on the researcher's harness", "command": "python3 -B fault_test.py out/fault_test.json", "seed": None,
  "inputs": files(os.path.join(REPO, "research/network-risk", W, "raw/receipts/block-83295215.json"), os.path.join(REPO, "research/network-risk", W, "raw/receipts/block-83195653.json"),
                  os.path.join(REPO, "research/network-risk", W, "scripts/segment.py"), os.path.join(REPO, "research/network-risk", W, "scripts/lib.py"), os.path.join(REPO, "research/network-risk", W, "out/cip64-pm-txs.json")),
  "result": "caught by the receipts root and by the proven balance in both blocks; not caught by the segmenter alone", "outputs": files("out/fault_test.json")},
 {"id": "faults planted into the verifier's own checks", "command": "python3 selftest_faults.py out/selftest_faults.json", "seed": 4042, "endpoint": "https://celo.drpc.org (header, proof), https://celo-rpc.publicnode.com (receipts)",
  "blocks": {str(J("selftest_faults.json")["block"]): J("selftest_faults.json")["hash"]}, "result": "%d of %d caught" % (J("selftest_faults.json")["caught"], J("selftest_faults.json")["planted"]), "outputs": files("out/selftest_faults.json")},
 {"id": "source read by the other client", "command": "curl https://raw.githubusercontent.com/celo-org/op-geth/celo-v2.2.5/<file> (kept in the session scratch directory, not in the repository)", "seed": None,
  "inputs": {"core/state_transition.go": "sha256 prefix 7ef73400843b06ad", "core/celo_state_transition.go": "sha256 prefix 3824ab12cebeba21", "contracts/fee_currencies.go": "sha256 prefix 9638638de4939f25",
             "core/vm/celo_contracts.go": "sha256 prefix 73d374cde0fb0ac6", "celo-kona handler.rs at tag celo/reth-v1.0.10": "sha256 prefix 8df14f9143f8c281, 3,093 lines",
             "op-succinct OPSuccinctFaultDisputeGame.sol at tag v2.0.0": "sha256 prefix 47a2e054edafcd5f"}},
 {"id": "verdicts", "command": "python3 build_verdicts.py; python3 ../../../tools/validate.py verdicts ../op-stack-custom-gas.verdicts.json", "seed": None,
  "outputs": files(os.path.join(HERE, "..", "op-stack-custom-gas.verdicts.json"))},
]
m = {"unit": "op-stack-custom-gas", "role": "independent verifier", "cycle": 40, "date": "2026-11-30", "workDir": os.path.relpath(HERE, REPO), "cwdForCommands": os.path.relpath(HERE, REPO),
     "python": "python3 with the pysha3 module for keccak256; no file of research/network-risk/tools/opdiff is imported by the verifier's scripts (fault_test.py imports the researcher's scripts on purpose)",
     "buildStrings": builds, "scripts": files(*scripts), "results": results,
     "notRepeated": "The unit's 54,843 header walk for its 64 blocks, its explorer trace check and its 1,279 block sample were read and not rerun.",
     "allOutputFiles": {os.path.relpath(p, REPO): sha(p) for p in sorted(glob.glob(os.path.join(O, "*")))}}
json.dump(m, open(os.path.join(HERE, "MANIFEST.json"), "w"), indent=1)
print("MANIFEST written,", len(results), "results,", len(m["allOutputFiles"]), "output files")
