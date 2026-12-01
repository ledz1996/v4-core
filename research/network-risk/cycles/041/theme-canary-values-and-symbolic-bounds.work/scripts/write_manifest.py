import json, hashlib, os, glob
def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()
C = json.load(open('raw/routeC-run1.json'))
eps = [{'chainId': e['chainId'], 'url': e['url'], 'buildBefore': e.get('before'), 'buildAfter': e.get('after'), 'block': e.get('block'), 'blockHash': e.get('blockHash'), 'codeSha256': e.get('codeSha256'), 'err': e.get('err')} for e in C['endpoints']]
MR = json.load(open('raw/routeC-mustrevert.json'))
mr = [{'fee': a['fee'], 'chainId': a['chainId'], 'url': a['url'], 'build': a.get('before'), 'block': a.get('block'), 'blockHash': a.get('blockHash'), 'reverted0x93dafdf1': a.get('swapRevertedWithSafeCastOverflow'), 'err': a.get('err')} for a in MR['answers']]
LG = json.load(open('raw/routeC-logs.json'))
lg = [{'chainId': a['chainId'], 'url': a['url'], 'build': a.get('before'), 'block': a.get('block'), 'blockHash': a.get('blockHash'), 'swapLogsReturned': {k: len(v) for k, v in a.get('seq', {}).items()}, 'err': a.get('err')} for a in LG]
files = sorted(set(glob.glob('scripts/*.py') + glob.glob('out/*') + glob.glob('raw/*') + glob.glob('forge/results/*') + glob.glob('forge/test/**/*.sol', recursive=True) +
                   ['forge/foundry.toml', 'build/gomodel/model.go', 'build/gomodel/main41.go', 'build/gomodel/go.mod', 'prereg.json', 'CANARY-values.json']))
srcs = sorted(glob.glob('/home/user/v4-core/src/**/*.sol', recursive=True))
m = {
 'unit': 'theme-canary-values-and-symbolic-bounds', 'cycle': 41, 'written': '2026-12-01',
 'tools': {'forge': '1.5.1-stable b0a9dd9ceda36f63e2326ce530c10e6916f4b8a2', 'solc': '0.8.26 (via_ir, optimizer_runs 44444444, evm cancun)', 'halmos': '0.3.3', 'z3': '4.12.6', 'go': 'go1.24.7 linux/amd64', 'python': '3'},
 'seeds': 'none: every input is a fixed constant or a directed word list; no random sampling was used in this unit',
 'results': [
  {'id': 'R1 route D (forge, revm)', 'command': 'cd forge && forge test --root . --match-contract CanaryTest', 'outputs': ['forge/results/current.json', 'forge/results/tight.json', 'forge/results/tight128.json', 'out/routeD.json']},
  {'id': 'R2 route A (fresh python formulas)', 'command': 'python3 -I scripts/routeA.py out/routeA.json', 'outputs': ['out/routeA.json']},
  {'id': 'R3 route B (Go model)', 'command': 'cd build/gomodel && go build -o gm41 . && ./gm41 > ../../out/routeB.json', 'outputs': ['out/routeB.json']},
  {'id': 'R4 route C (deployed runtime by eth_call)', 'command': 'python3 scripts/routeC.py raw/routeC-run1.json', 'endpoints': eps, 'outputs': ['raw/routeC-run1.json']},
  {'id': 'R5 four-route comparison', 'command': 'python3 -I scripts/cmp.py A=out/routeA.json B=out/routeB.json C=out/routeC-eth.json D=out/routeD.json ; python3 -I scripts/build_canary_values.py (asserts every key equal on A, B, D and all 11 route C endpoints)', 'outputs': ['CANARY-values.json']},
  {'id': 'R6 harness, planted constants', 'command': 'PLANT=1 for each route: python3 -I scripts/routeA.py out/routeA-plant1.json 1 ; (cd build/gomodel && PLANT=1 ./gm41) ; PLANT=1 ONLY=publicnode python3 scripts/routeC.py raw/routeC-plant1.json ; (cd forge && PLANT=1 forge test --root . --match-contract CanaryTest) ; then scripts/cmp.py with one planted route against three clean ones', 'outputs': ['out/harness-plant-A.json', 'out/harness-plant-B.json', 'out/harness-plant-C.json', 'out/harness-plant-D.json']},
  {'id': 'R7 Swap logs by trace', 'command': 'python3 scripts/routeC_logs.py raw/routeC-logs.json', 'endpoints': lg, 'outputs': ['raw/routeC-logs.json']},
  {'id': 'R8 z3 bounds (H2 method 1)', 'command': 'python3 -I scripts/z3_bounds.py out/z3-bounds.json ; same with argument 1 and 2 for the planted encodings', 'outputs': ['out/z3-bounds.json', 'out/z3-bounds-plant1.json', 'out/z3-bounds-plant2.json']},
  {'id': 'R9 halmos bounds (H2 method 2)', 'command': "cd forge && halmos --root . --contract BoundsTest --function 'check_(tight_w69|current_s5_w89|tight_s5_w89)' --solver-timeout-assertion 0 ; and --contract BoundsPlantTest for the planted copy", 'outputs': ['out/halmos-run.txt', 'out/halmos-plant.txt', 'out/swapmathfree.diff'], 'note': 'check_fee_injective was started and stopped after about 10 minutes without an answer (nonlinear mulDiv with two free operands); the same property is covered by z3 query "wrong w6 leaves the log equal" only.'},
  {'id': 'R10 route A sweeps and must-revert', 'command': 'python3 -I scripts/routeA_sweep.py out/routeA-sweep.json ; inline sweep for current written to out/routeA-current-sweep.json', 'outputs': ['out/routeA-sweep.json', 'out/routeA-current-sweep.json']},
  {'id': 'R11 must-revert by eth_call', 'command': 'python3 scripts/routeC_mustrevert.py raw/routeC-mustrevert.json', 'endpoints': mr, 'outputs': ['raw/routeC-mustrevert.json']},
  {'id': 'R12 transient storage', 'command': 'cd forge && TAG=isolate forge test --root . --isolate --match-contract TransientTest ; TAG=oneTx forge test --root . --match-contract TransientTest', 'outputs': ['forge/results/transient-isolate.txt', 'forge/results/transient-oneTx.txt', 'forge/results/stale-isolate.txt', 'forge/results/stale-oneTx.txt']}],
 'inputsSha256': {**{p: sha(p) for p in srcs}, '/home/user/v4-core/research/network-risk/tools/opdiff/pmdiff.py': sha('/home/user/v4-core/research/network-risk/tools/opdiff/pmdiff.py'), '/home/user/v4-core/research/network-risk/tools/opdiff/evm.py': sha('/home/user/v4-core/research/network-risk/tools/opdiff/evm.py'), '/home/user/v4-core/research/network-risk/state/networks.json': sha('/home/user/v4-core/research/network-risk/state/networks.json')},
 'filesSha256': {p: sha(p) for p in files if os.path.isfile(p)}}
json.dump(m, open('MANIFEST.json', 'w'), indent=1)
print(len(m['filesSha256']), len(m['inputsSha256']))
