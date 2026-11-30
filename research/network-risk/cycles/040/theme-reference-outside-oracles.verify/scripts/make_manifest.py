"""Writes MANIFEST.json for the verification of unit theme-reference-outside-oracles."""
import json, os, hashlib
V = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); NR = os.path.join(V, '..', '..', '..'); REPO = os.path.join(NR, '..', '..')
def sha(p):
    p = os.path.join(V, p)
    return hashlib.sha256(open(p, 'rb').read()).hexdigest() if os.path.isfile(p) else None
def files(paths): return [{'path': p, 'sha256': sha(p)} for p in paths]
def j(p): return json.load(open(os.path.join(V, p)))
T = '../../../tools/opdiff/'; SC = 'scripts/'
common_r1 = [T + 'battery.py', T + 'targeted.py', T + 'evm.py']
pm_in = ['../../../build/PoolManager.json', SC + 'asm.py', SC + 'pmworld.py', SC + 'pmgen.py', SC + 'rpclib.py', '../../../../../out/IHooks.sol/IHooks.json']
res = []
def add(i, what, command, seed, endpoints, inputs, outputs, note=None):
    r = {'id': i, 'what': what, 'command': command, 'seed': seed, 'endpoints': endpoints, 'inputs': files(inputs), 'outputs': files(outputs)}
    if note: r['note'] = note
    res.append(r)
g1 = j('out/r1_rpc_geth.json')['results'][0]; g2 = j('out/r1_rpc_geth2.json')['results'][0]; rr = j('out/r1_rpc_reth.json')['results'][0]
def ep(r): return {'url': r['url'], 'build': r['build'], 'block': r['block'], 'blockHash': r['blockHash']}
add('R1-lib-uint256', 'battery and targeted vectors recomputed from operands with holiman/uint256 v1.3.2',
    'cd scripts/u256 && GOFLAGS=-mod=mod GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local go build -o <bin> . && cd .. && python3 r1_lib.py <bin> ../out/r1_uint256.json',
    'battery.vectors(seed=20261124), targeted.vectors(seed=681)', [], common_r1 + [SC + 'r1_lib.py', SC + 'u256/main.go', SC + 'u256/go.mod', SC + 'u256/go.sum', 'dl/geth-v1.17.9/instructions.go'], ['out/r1_uint256.json'],
    'go 1.24.7. Module zip hash h1:a9EgMPSC1AAaj1SZL5zIQD3WbwTuHrMGOerLjGmM/TA= equals the line served by https://sum.golang.org/lookup/github.com/holiman/uint256@v1.3.2. The module was already in /root/go/pkg/mod; nothing was downloaded.')
add('R1-lib-intx', 'the same vectors recomputed with intx v0.13.0 in the way evmone v0.15.0 instructions.hpp does',
    'g++ -std=c++20 -O2 -DINTX_HEADER=\'"<abs path>/dl/intx/intx-v0.13.0.hpp"\' -o <bin> scripts/intxrun/main.cpp && python3 scripts/r1_lib.py <bin> out/r1_intx.json',
    'as above', [], common_r1 + [SC + 'r1_lib.py', SC + 'intxrun/main.cpp', 'dl/intx/intx-v0.13.0.hpp', 'dl/evmone/instructions-v0.15.0.hpp'], ['out/r1_intx.json'], 'g++ 13.3.0')
add('R1-rpc', 'battery dispatcher by eth_call with a code override on Ethereum nodes', 'cd scripts && python3 r1_rpc.py ../out/<name>.json <url>', 'as above', [ep(g1), ep(g2), ep(rr)],
    common_r1 + [SC + 'r1_rpc.py', SC + 'rpclib.py'], ['out/r1_rpc_geth.json', 'out/r1_rpc_geth2.json', 'out/r1_rpc_reth.json'],
    'The provider ethereum-json-rpc.stakely.io answered web3_clientVersion with three different strings in this session (Geth/v1.17.5, Geth/v1.17.9, Tenderly/1.0), so its client label is not reliable; the blockpi run is the go-ethereum run relied on.')
add('R1-faults', 'twelve faults planted in memory in evm.REF, compared with the uint256 answers', 'cd scripts && python3 r1_faults.py <bin> ../out/r1_faults.json', 'none', [], common_r1 + [SC + 'r1_faults.py'], ['out/r1_faults.json'])
t = j('out/r2_trace.json')
add('R2-trace', 'pyevm.py against go-ethereum debug_traceCall on the PoolManager runtime, step by step', 'cd scripts && python3 r2_trace.py ../out/r2_trace.json 100 160 30000', 'generator seeds 100 to 204 (25 skipped as longer than 30,000 steps)',
    [{'url': t['geth']['url'], 'build': t['geth']['build'], 'block': t['geth']['block'], 'blockHash': t['geth']['blockHash']}, {'url': t['reth']['url'], 'build': t['reth']['build'], 'block': 'latest at call time'}],
    pm_in + [T + 'pyevm.py', T + 'evm.py', SC + 'r2_trace.py', SC + 'r2_probe.py', SC + 'pyevm_feed.py'], ['out/r2_trace.json', 'out/r2_trace.log'])
f = j('out/r2_faults.json')
add('R2-faults', '22 faults planted in a copy of pyevm.py held in memory, each compared with 24 go-ethereum traces', 'cd scripts && python3 r2_faults.py ../out/r2_faults.json 100 12', 'generator seeds from 100',
    [{'url': 'https://docs-demo.quiknode.pro', 'build': f['geth'], 'block': f['block'], 'blockHash': f['blockHash']}], pm_in + [T + 'pyevm.py', SC + 'r2_faults.py', SC + 'r2_trace.py'], ['out/r2_faults.json'])
for name in ('r3_sqrt_reth', 'r3_sqrt_geth', 'r3_tick_reth', 'r3_tick_geth'):
    d = j(f'out/{name}.json')
    add('R3-' + name[3:], 'TickMathTest wrapper (solc output of src/libraries/TickMath.sol) by eth_call, compared with v4math.py', f"cd scripts && python3 r3_tick.py ../out/{name}.json {d['url']} {d['mode']} {d['step']}", 'random prices: random.Random(40)',
        [ep(d)], [T + 'v4math.py', T + 'evm.py', SC + 'r3_tick.py', SC + 'asm.py', '../../../../../out/TickMathTest.sol/TickMathTest.json', '../../../../../src/libraries/TickMath.sol', '../../../../../src/libraries/BitMath.sol'], [f'out/{name}.json'])
d = j('out/r3_swap.json')
add('R3-swap', 'one step swaps through the PoolManager runtime by eth_call, compared with v4math.py', 'cd scripts && python3 r3_swap.py ../out/r3_swap.json 2026 2500 https://eth-mainnet.public.blastapi.io https://ethereum.public.blockpi.network/v1/rpc/public', 'random.Random(2026)',
    [ep(r) for r in d['results']], pm_in + [T + 'v4math.py', SC + 'r3_swap.py'], ['out/r3_swap.json', 'out/r3_swap.log'])
d = j('out/r3_faults.json')
add('R3-faults', 'eleven faults planted in memory in v4math.py against node answers fetched once', 'cd scripts && python3 r3_faults.py ../out/r3_faults.json https://eth-mainnet.public.blastapi.io 400', 'random.Random(77)',
    [{'url': d['url'], 'build': d['build'], 'block': d['block'], 'blockHash': d['blockHash']}], [T + 'v4math.py', SC + 'r3_faults.py', SC + 'r3_swap.py', SC + 'r3_tick.py'], ['out/r3_faults.json'])
d = j('out/anchor_pm.json')
add('anchor', 'PoolManager account, code hash and slots 0 and 2 proven against a header that two providers serve', 'python3 ../../../tools/opdiff/anchor.py verify https://ethereum.public.blockpi.network/v1/rpc/public 0x000000000004444c5dc75cB358380D2e3dE08A90 latest 0x0 0x2 --second https://ethereum-rpc.publicnode.com (after anchor.py selftest, which printed selftest OK)',
    'none', [{'url': d['rpc'], 'build': d['client'], 'block': d['block'], 'blockHash': d['blockHash'], 'stateRoot': d['stateRoot']}, {'url': d['second']['rpc'], 'build': d['second']['client'], 'sameHashAndRoot': d['second']['sameHashAndRoot']}],
    [T + 'anchor.py', '../../../build/PoolManager.json'], ['out/anchor_pm.json'], 'keccak256 of the build runtime with the immutable set to the deployed address is 0x785f1014552b7ce7d5fb7d0c970ca60edee94fd00425d7ca21609acac7ce1293, the proven code hash.')
d = j('out/f0_census.json')
add('F0-census', 'operands of every MULMOD and ADDMOD that the fetched Ethereum tests execute, read from go-ethereum traces', 'cd scripts && python3 f0_census.py ../out/f0_census.json', 'none',
    [{'url': 'https://docs-demo.quiknode.pro', 'build': d['geth'], 'block': d['block'], 'blockHash': d['blockHash']}],
    [SC + 'f0_census.py', 'out/fetch-index.json', 'out/fetch-legacy-vm.json', 'dl/tests/mulmodFiller.yml', 'dl/tests/execution-specs_master-tests_benchmark_compute_instruction_test_arithmetic.py', 'dl/ruint/CHANGELOG.md', 'dl/ruint/modular-v1.21.1.rs'], ['out/f0_census.json'],
    'Test files were downloaded again into dl/census (1,182 JSON files and 1,394 fillers, names are the first 24 hex digits of the sha256 of the URL). The URL lists are the researcher\'s fetch-index.json and fetch-legacy-vm.json, used as a list of names only.')
add('Step3-fault', 'one fault of the verifier (SIGNEXTEND with index 2 or 15 unchanged when the sign bit and a higher bit are set) run through the researcher\'s four layers', 'scripts/step3_run.sh, then the comparison printed into out/step3/FV.summary.json', 'none', [],
    ['build/pyevm_FV.py', T + 'pyevm.py', 'out/step3/subset.json', 'their_scripts/vmtests.py', 'their_scripts/run_all.py', 'their_scripts/run_step_all.py', 'their_scripts/stepcompare.py', 'their_scripts/statetests.py', 'their_scripts/battery_local.py', 'their_scripts/specrun.py',
     'out/vmtests-pyevm.json', 'out/statetests-pyevm.json', 'out/stepcompare-gasfeed.json'],
    ['out/step3/FV.vmtests.json', 'out/step3/FV.statetests.json', 'out/step3/FV.stepcompare.json', 'out/step3/FV.battery.json', 'out/step3/FV.summary.json'],
    'their_scripts, dl/est, dl/ethereum-rlp, dl/ethereum-types, dl/execution-specs, dl/index, dl/legacytests, build/shims, build/keccak and five files in out are symbolic links into the researcher\'s work directory, so that their scripts write only here. tools/opdiff/pyevm.py was not modified. The fault differs from the two candidates named in replication.json; it was chosen after reading the researcher\'s list of 20, as the plan allowed, to test an operand shape the PoolManager uses.')
man = {'unit': 'theme-reference-outside-oracles', 'role': 'independent verifier', 'date': '2026-11-30', 'machine': 'linux x86-64, python 3.13.18, go 1.24.7, g++ 13.3.0', 'replicationPlan': {'path': 'replication.json', 'sha256': sha('replication.json')},
       'buildStrings': 'All endpoints here are Ethereum providers used as outside judges of the reference tools, not the review\'s network endpoints. No rerun of the vector battery on the 21 networks was owed or done by this verification.', 'results': res}
json.dump(man, open(os.path.join(V, 'MANIFEST.json'), 'w'), indent=1)
missing = [(r['id'], f['path']) for r in res for f in r['inputs'] + r['outputs'] if f['sha256'] is None]
print(len(res), 'results; files without hash:', missing)
