"""Write MANIFEST.json for unit theme-reference-outside-oracles: for each result the command, the seed, the inputs and
outputs with sha256. This unit made no RPC call, so no endpoint, build string, block number or block hash applies."""
import json, os, hashlib, time, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); R = os.path.join(W, '..', '..', '..')
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
def tree(d):
    out = {}
    for dp, dn, fn in os.walk(os.path.join(W, d)):
        dn[:] = [x for x in dn if x != '__pycache__']
        for f in sorted(fn):
            p = os.path.join(dp, f); out[os.path.relpath(p, W)] = sha(p)
    return out
dl = tree('dl'); json.dump(dl, open(os.path.join(W, 'out', 'dl-sha256.json'), 'w'), indent=0, sort_keys=True)
def o(*names): return {n: (sha(os.path.join(W, n)) if os.path.exists(os.path.join(W, n)) else 'missing') for n in names}
def otree(d): t = tree(d); h = hashlib.sha256(json.dumps(t, sort_keys=True).encode()).hexdigest(); return {d + '/ (%d files, sha256 of the sorted name to sha256 map)' % len(t): h}
TOOLS = {'tools/opdiff/' + f: sha(os.path.join(R, 'tools', 'opdiff', f)) for f in ('pyevm.py', 'evm.py', 'v4math.py', 'battery.py', 'targeted.py', 'pmdiff.py', 'pmdiff2.py')}
EMU = os.path.join(R, 'cycles', '038', 'theme-ethereum-client-binaries-lift.work', 'scripts', 'emu')
TOOLS.update({'cycles/038/theme-ethereum-client-binaries-lift.work/scripts/emu/' + f: sha(os.path.join(EMU, f)) for f in ('x86emu.py', 'x86emu2.py', 'x86vec.py', 'a64emu.py')})
TOOLS['build/PoolManager.json'] = sha(os.path.join(R, 'build', 'PoolManager.json'))
TESTS = {'test/libraries/' + f: sha(os.path.join(R, '..', '..', 'test', 'libraries', f)) for f in ('TickMath.t.sol', 'SqrtPriceMath.t.sol', 'SwapMath.t.sol', 'FullMath.t.sol', 'BitMath.t.sol', 'UnsafeMath.t.sol')}
spec_files = {k: v for k, v in dl.items() if k.startswith('dl/execution-specs/') or k.startswith('dl/ethereum-types/') or k.startswith('dl/ethereum-rlp/')}
results = [
 {'id': 'R01', 'what': 'opcode census of the PoolManager runtime', 'command': 'python3 scripts/census.py', 'seed': None, 'inputs': {'build/PoolManager.json': TOOLS['build/PoolManager.json']}, 'outputs': o('out/census.json')},
 {'id': 'R02', 'what': 'download of fillers, filled state tests, old VM tests and the execution specification (2026-11-30; branches master and main, no commit id is served by raw.githubusercontent.com, so every file is pinned by sha256)',
  'command': 'curl https://data.jsdelivr.com/v1/packages/gh/ethereum/execution-spec-tests@main?structure=flat > dl/index/est-main-flat.json; python3 scripts/fetch_fillers.py; python3 scripts/fetch_legacy_vm.py; curl of the files named in dl/execution-specs, dl/ethereum-types, dl/ethereum-rlp from raw.githubusercontent.com/ethereum/<repo>/master/<path>',
  'seed': None, 'inputs': {}, 'outputs': {**o('out/fetch-index.json', 'out/fetch-legacy-vm.json', 'out/dl-sha256.json'), 'files under dl/': len(dl), 'specification files': len(spec_files)}},
 {'id': 'R03', 'what': 'fresh keccak sponge against OpenSSL SHA3-256 and evm.py keccak against the fresh sponge', 'command': 'gcc -O2 -shared -fPIC -o build/keccak/libkeccak_fresh.so build/keccak/keccak_fresh.c; python3 scripts/keccak_check.py', 'seed': 4001,
  'inputs': o('build/keccak/keccak_fresh.c'), 'outputs': o('out/keccak-check.json')},
 {'id': 'R04', 'what': 'pyevm.py on the old VM tests', 'command': 'python3 scripts/vmtests.py --out out/vmtests-pyevm.json; python3 scripts/vm_diff_check.py', 'seed': None, 'inputs': o('out/fetch-legacy-vm.json'), 'outputs': o('out/vmtests-pyevm.json', 'out/vm-diff-check.json')},
 {'id': 'R05', 'what': 'pyevm.py on the state tests against the fillers expected storage', 'command': 'python3 scripts/run_all.py out/statetests-pyevm.json --timeout 120', 'seed': None, 'inputs': o('out/fetch-index.json'), 'outputs': o('out/statetests-pyevm.json', 'out/statetests-pyevm.log')},
 {'id': 'R06', 'what': 'execution specification on the state tests, state root against the hash in each filled test', 'command': 'python3 scripts/run_spec_all.py out/statetests-spec.json --timeout 240', 'seed': None, 'inputs': o('out/fetch-index.json'), 'outputs': o('out/statetests-spec.json', 'out/statetests-spec.log')},
 {'id': 'R07', 'what': 'first cause of each difference between pyevm.py and the fillers', 'command': 'python3 scripts/triage.py --results out/statetests-pyevm.json --out out/triage.json', 'seed': None, 'inputs': o('out/statetests-pyevm.json'), 'outputs': o('out/triage.json')},
 {'id': 'R08', 'what': 'step by step comparison of pyevm.py with the specification on the state tests', 'command': 'python3 scripts/run_step_all.py out/stepcompare-pyevm.json; python3 scripts/run_step_all.py out/stepcompare-gasfeed.json --gasfeed; python3 scripts/run_step_all.py out/stepcompare-gasfeed-addendum.json --gasfeed --files out/invalid-files.json',
  'seed': None, 'inputs': o('out/fetch-index.json', 'out/invalid-files.json'), 'outputs': o('out/stepcompare-pyevm.json', 'out/stepcompare-gasfeed.json', 'out/stepcompare-gasfeed-addendum.json'),
  'note': 'stepcompare-gasfeed.json was produced before the trace alignment at undefined opcodes was added to stepcompare.py; the addendum reruns the two affected files and one control file with the final script.'},
 {'id': 'R09', 'what': 'the review battery (185,529 vectors, seeds 20261124 and 681 inside battery.py and targeted.py) run locally in pyevm.py and in the execution specification; reference faults planted in memory',
  'command': 'python3 scripts/battery_local.py --engine pyevm --out out/battery-local-pyevm.json; python3 scripts/battery_local.py --engine spec --out out/battery-local-spec.json; for op in MULMOD SAR SIGNEXTEND SDIV SMOD BYTE ADDMOD SHL SHR SLT DIV EXP MULMOD_ALLONES: python3 scripts/battery_local.py --engine spec --break-ref $op --stop-at 1 --out out/refbreak/spec-$op.json',
  'seed': 'battery.vectors(seed=20261124), targeted.vectors(seed=681)', 'inputs': {k: TOOLS[k] for k in ('tools/opdiff/battery.py', 'tools/opdiff/targeted.py', 'tools/opdiff/evm.py')}, 'outputs': {**o('out/battery-local-pyevm.json', 'out/battery-local-spec.json'), **otree('out/refbreak')}},
 {'id': 'R10', 'what': 'twenty faults planted in copies of pyevm.py: caught by outside tests, caught by the review battery', 'command': 'python3 scripts/make_faults.py; python3 scripts/run_faults.py', 'seed': None,
  'inputs': {**o('out/faults.json'), **otree('build/faults')}, 'outputs': {**o('out/fault-matrix.json', 'out/fault-matrix.log'), **otree('out/faults')}},
 {'id': 'R11', 'what': 'v4math.py against the authors test values and fresh integer arithmetic; ten planted faults', 'command': 'python3 scripts/v4math_vectors.py; python3 scripts/v4math_faults.py', 'seed': '4002 (vectors), 4003 (fault runs)',
  'inputs': {**TESTS, 'tools/opdiff/v4math.py': TOOLS['tools/opdiff/v4math.py']}, 'outputs': o('out/v4math-vectors.json', 'out/v4math-faults.json')},
 {'id': 'R12', 'what': 'MULMOD and ADDMOD operand census of the fetched tests, once with pyevm.py and once with the specification', 'command': 'python3 scripts/operand_census.py; python3 scripts/operand_census_spec.py', 'seed': None, 'inputs': o('out/fetch-index.json', 'out/fetch-legacy-vm.json'),
  'outputs': o('out/operand-census.json', 'out/operand-census-spec.json')},
 {'id': 'R13', 'what': 'PoolManager runtime in pyevm.py and in the execution specification on the 550 scripts of pmdiff and pmdiff2, step by step', 'command': 'for i in 0 1 2: python3 scripts/pm_spec_compare.py out/pmspec/shard$i.json $i/3; merge as in out/pmspec (inline python in the shell history of this unit, reproduced in MANIFEST note)',
  'seed': 'pmdiff.script Random(7_2026_11_24), pmdiff2.script Random(11_2026_11_24), as tools/opdiff/bytecode.py', 'inputs': {k: TOOLS[k] for k in ('build/PoolManager.json', 'tools/opdiff/pmdiff.py', 'tools/opdiff/pmdiff2.py', 'tools/opdiff/pyevm.py')},
  'outputs': {**o('out/pm-spec-compare.json'), **otree('out/pmspec')}, 'note': 'merge: concatenate the records of the three shard files, add the perOpcode counters, sum stepsEqual.'},
 {'id': 'R14', 'what': 'x86-64 model against the processor of this machine on the same machine code', 'command': 'scripts/cpu/build.sh; python3 scripts/cpu/run_cpu.py 4; python3 scripts/cpu/run_cpu_faults.py',
  'seed': 'gcc-O2 shards 5000 to 5003, other builds 6000 to 6400, vector scans 7000 to 7100, keccak 8000 to 8107, fault runs 4242', 'inputs': {**o('scripts/cpu/routines.c', 'scripts/cpu/scan.c', 'build/cpu/SHA256SUMS', 'build/cpu/TOOLCHAIN'), **{k: v for k, v in TOOLS.items() if 'emu/x86' in k}},
  'outputs': {**o('out/cpu-model.json', 'out/cpu-model.log', 'out/cpu-faults.json'), **otree('out/cpu'), **otree('out/cpufaults')}, 'machine': open('/proc/cpuinfo').read().split('model name')[1].split('\n')[0].strip(': \t')},
 {'id': 'R15', 'what': 'AArch64 model on clang AArch64 code against the x86-64 processor on gcc code from the same C source', 'command': 'scripts/cpu/build_a64.sh; python3 scripts/cpu/run_a64.py 4', 'seed': '9000 to 9003 per routine, keccak 9100 to 9103',
  'inputs': {**o('scripts/cpu/routines.c', 'build/a64/SHA256SUMS', 'build/a64/TOOLCHAIN'), **{k: v for k, v in TOOLS.items() if 'a64emu' in k}}, 'outputs': {**o('out/a64-model.json', 'out/a64-faults.json'), **otree('out/a64')}, 'faultCommand': 'python3 scripts/cpu/a64_faults.py (seed 4343)'},
 {'id': 'R16', 'what': 'per opcode table', 'command': 'python3 scripts/build_oracle.py; cp out/reference-oracle.json ../../../state/reference-oracle.json', 'seed': None, 'inputs': {}, 'outputs': o('out/reference-oracle.json', 'out/cleared-dependence.json')},
]
man = {'unit': 'theme-reference-outside-oracles', 'cycle': 40, 'writtenAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'workDir': 'research/network-risk/cycles/040/theme-reference-outside-oracles.work',
       'python': sys.version.split()[0] + ' (standard library and PyYAML ' + __import__('yaml').__version__ + '; no package was installed)',
       'endpoints': 'none. This unit made no JSON-RPC call. No result depends on a network build, a block number or a block hash. Hosts contacted: raw.githubusercontent.com (files) and data.jsdelivr.com (file listings of ethereum/execution-spec-tests, ethereum/execution-specs, ethereum-types, ethereum-rlp).',
       'buildStrings': 'not read: no endpoint was used. Build unchanged or changed has no bearing on a result of this unit.',
       'specification': {'package': 'ethereum/execution-specs, branch master, ethereum.__version__ ' + __import__('re').search(r'__version__ = "([^"]+)"', open(os.path.join(W, 'dl/execution-specs/src/ethereum/__init__.py')).read()).group(1),
                         'files': len(spec_files), 'standIns': o('build/shims/Crypto/Hash/keccak.py', 'build/shims/spec256k1/__init__.py', 'build/shims/Crypto/Util/asn1.py', 'build/shims/freshkeccak.py')},
       'sharedTools': TOOLS, 'code': tree('scripts'), 'prereg': o('prereg.json'), 'results': results,
       'notes': ['The session permission layer refused one command: a loop that fetched whatever module an import asked for and imported it at once. The two missing specification files (forks/cancun/state_tracker.py, state_mpt.py) were then fetched by name with curl and the specification was run from the local files.', 'The first CPU model run was stopped by the 30 minute limit for background commands of this session after ten routines; the plan was reduced for mulmod256, addmod256, the scans and keccak and restarted, reusing the finished shards.', 'Two of the four cores of this machine were in use by other processes during the timed runs.'],
       'stateFileWritten': 'research/network-risk/state/reference-oracle.json (the plan task of this unit names it as output); the previous content is kept in out/reference-oracle.previous.json'}
json.dump(man, open(os.path.join(W, 'MANIFEST.json'), 'w'), indent=1)
print('manifest written', len(results), 'results', len(dl), 'downloaded files')
