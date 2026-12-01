"""Writes MANIFEST.json: for each result the command, the seed, the endpoint with the build string it reported, the
block number and hash, and the sha256 of every input and output file. Usage: write_manifest.py <tag of the final snapshot>"""
import sys, os, json, hashlib, glob
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tag = sys.argv[1]
def sha(p):
    p = os.path.join(W, p)
    if not os.path.exists(p): return None
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for ch in iter(lambda: f.read(1 << 20), b''): h.update(ch)
    return h.hexdigest()
def files(*ps):
    out = {}
    for p in ps:
        for q in sorted(glob.glob(os.path.join(W, p))) or [os.path.join(W, p)]:
            r = os.path.relpath(q, W); out[r] = sha(r)
    return out
J = lambda n: json.load(open(os.path.join(W, n)))
mm = J('raw/mega-pm-all.meta.json'); prof = J('out/profile-reads.json'); mb = J('out/monad-bloom.json'); cov = J('out/coverage.json')
MEGA = 'https://mainnet.megaeth.com/rpc (%s)' % mm['before']; MON = 'https://rpc.monad.xyz (Monad/0.16.7)'
runs = sorted(os.path.basename(d) for d in glob.glob(W + '/out/run-*'))
R = []
def add(id, command, seed, endpoint, block, inputs, outputs, note=None):
    e = {'id': id, 'command': command, 'seed': seed, 'endpoint': endpoint, 'block': block, 'inputs': inputs, 'outputs': outputs}
    if note: e['note'] = note
    R.append(e)
add('prereg', 'written by hand before any block, witness or log was read', None, None, None, {}, files('prereg.json'))
add('validator-build', 'cd build/sv-census && CARGO_HOME=$PWD/../cargohome CARGO_TARGET_DIR=$PWD/../target cargo build --release --offline --locked -p stateless-validator ; cp ../target/release/stateless-validator ../stateless-validator.c41',
    None, None, None, files('build/revm-interpreter/src/c41.rs', 'build/revm-interpreter/src/census.rs', 'build/revm-interpreter/src/interpreter.rs', 'build/revm-interpreter/src/instructions/arithmetic.rs',
                             'build/sv-census/crates/stateless-core/src/executor.rs', 'build/sv-census/bin/stateless-validator/src/chain_sync.rs', 'build/sv-census/Cargo.lock'),
    files('build/stateless-validator.c41', 'build/build1.log', 'build/build2.log', 'build/build3.log'),
    'source of megaeth-labs/stateless-validator at commit e1618ed7f8b6d57d845a355cc3b98d0d35fd80a8 (replay.rs, executor.rs, chain_sync.rs and Cargo.toml fetched from raw.githubusercontent.com in this session and compared: only additions), revm-interpreter 37.0.3 with the cycle 33 census hook, the cycle 40 environment plant (three modes added) and the cycle 41 record and plant driver; registry and git sources through links to the cycle 33 cargo home; build intermediates under build/target deleted afterwards. A first build of the unmodified cycle 40 source gave sha256 4c554cd095c1f191f6111178dce2fb67e6b4bd953c6237762ea7604904616925, which differs from the cycle 40 binary 7f9900ac... because the build path is embedded.')
add('upstream-source-compare', 'curl https://raw.githubusercontent.com/megaeth-labs/stateless-validator/e1618ed7f8b6d57d845a355cc3b98d0d35fd80a8/<file> ; diff', None, 'raw.githubusercontent.com', None, {}, files('raw/upstream/*'))
add('mega-pm-logs', 'python3 scripts/megalogs41.py https://mainnet.megaeth.com/rpc 0xacb7e78fa05d562e0a5d3089ec896d57d057d38e 0 raw/mega-pm-all', None, MEGA, {'number': mm['head'], 'hash': mm['headHash'], 'tag': 'finalized'},
    files('scripts/megalogs41.py', 'scripts/rpc.py'), files('raw/mega-pm-all.blocks.txt', 'raw/mega-pm-all.meta.json'))
add('census-block-order', 'python snippet in the session: blocks of raw/mega-pm-all.blocks.txt not yet done, shuffled with random.Random(4141), split in three (raw/shuf?.txt); later lists (shufB, shufC) are the same order minus the blocks done',
    4141, None, None, files('raw/mega-pm-all.blocks.txt', 'raw/inherited-pm-blocks.txt'), files('raw/part?.txt', 'raw/shuf?.txt', 'raw/shufB?.txt', 'raw/shufC?.txt', 'raw/rec?.txt'))
for r in cov['runs']:
    if r['run'].startswith('run-zero') or r['run'] == 'run-t4': continue
    kinds = 'C41_CAP=0 ' if r['run'].startswith('run-rec') else (('' if r['run'].startswith(('run-old', 'run-shufA')) else 'C41_K0=2,3,1 C41_K1=0,1 C41_K2=0 ') + ('C41_CAP=16 ' if r['run'].startswith('run-shufC') else ''))
    lst = {'run-old': 'raw/part%s.txt', 'run-shufA': 'raw/shuf%s.txt', 'run-shufBa': 'raw/shufB%s.txt', 'run-shufC': 'raw/shufC%s.txt', 'run-rec': 'raw/rec%s.txt'}
    pre = [k for k in lst if r['run'].startswith(k)][-1]; i = r['run'][-1]
    add('census-' + r['run'], '%sBIN=build/stateless-validator.c41 scripts/c41run.sh %s %s   (runs other than run-rec were stopped by hand before the list was exhausted; block records are complete up to the last H line)' % (kinds, r['run'][4:], lst[pre] % i),
        None, 'https://mainnet.megaeth.com/rpc (%s before, %s after)' % (r.get('client-before'), r.get('client-after')), 'one line per block with number and hash in out/%s/results.jsonl' % r['run'],
        files(lst[pre] % i, 'scripts/c41run.sh', 'build/stateless-validator.c41'), files('out/%s/c41.txt.gz' % r['run'], 'out/%s/results.jsonl' % r['run']), 'results: %s' % json.dumps(r.get('results')))
add('census-analysis', 'gunzip -k out/run-*/c41.txt.gz ; scripts/finalize.sh %s   (snapshot, scripts/analyse.py, scripts/litcensus.py with and without LFAULT=1, scripts/megalink.py, scripts/build_research.py, tools/validate.py)' % tag,
    None, 'https://mainnet.megaeth.com/rpc and https://rpc-megaeth-mainnet.globalstake.io (builds in out/megalink-%s.json)' % tag, None,
    files('scripts/finalize.sh', 'scripts/analyse.py', 'scripts/model.py', 'scripts/litcensus.py', 'scripts/megalink.py', 'scripts/build_research.py', '../../040/theme-producer-evidence-substitutes.work/out/mega-classified.json'),
    files('out/an-%s.json' % tag, 'out/an-%s-lit.json' % tag, 'out/lit-%s.json' % tag, 'out/lit-fault.json', 'out/megalink-%s.json' % tag, 'out/coverage.json', '../high-throughput.research.json'))
add('zero-plant-23678', 'C41_CAP=16 C41_K0= C41_K1= C41_K2=4,0 C41_LIT=0 BIN=build/stateless-validator.c41 scripts/c41run.sh zero23678 raw/zero23678.txt ; python3 scripts/analyse.py out/an-zero23678.json out/run-zero23678/c41.txt',
    4145, MEGA, 'hash per block in out/run-zero23678/results.jsonl', files('raw/zero23678.txt'), files('out/run-zero23678/c41.txt.gz', 'out/run-zero23678/results.jsonl', 'out/an-zero23678.json'))
add('known-blocks-t4', 'scripts/c41run.sh t4 raw/t4.txt', None, MEGA, 'blocks 18189931, 33234995, 33005279, 32993293; hashes in out/run-t4/results.jsonl', files('raw/t4.txt'), files('out/run-t4/c41.txt.gz', 'out/run-t4/results.jsonl'))
add('method2-seeded', 'python3 scripts/method2.py out/method2.json 3 4142 out/run-old0/c41.txt out/run-old1/c41.txt out/run-old2/c41.txt', 4142, MEGA, 'hash per block in out/method2.json', files('scripts/method2.py'), files('out/method2.json', 'out/method2.log'))
add('method2-by-class', 'EXAMPLES=out/an-old.json python3 scripts/method2.py out/method2-classes.json 0 0', None, MEGA, 'hash per block in out/method2-classes.json', files('out/an-old.json', 'scripts/method2.py'), files('out/method2-classes.json', 'out/method2-classes.log'))
add('all-at-once-vs-single', 'python3 scripts/blockor.py out/blockor.json 24 4146 out/run-old0/c41.txt out/run-old1/c41.txt out/run-old2/c41.txt', 4146, MEGA, 'blocks listed in out/blockor.json', files('scripts/blockor.py'), files('out/blockor.json', 'out/blockor.log'))
add('environment-plants-other-contracts', 'scripts/envplant.sh <name> <block> <addr:pc> <mode>  (0xec462cbf...:8535 on the seven blocks of raw/fee1e6-blocks.txt; 0x2b781c57...:13593 on block 19900840 with a control)', None, MEGA,
    'block and hash per line in out/envplant-summary.txt', files('scripts/envplant.sh', 'raw/fee1e6-blocks.txt'), files('out/envplant-summary.txt'))
add('mega-modify-liquidity', 'python3 scripts/megamod.py 33267760 out/mega-modify.json', None, MEGA, {'number': mm['head'], 'hash': mm['headHash']}, files('scripts/megamod.py'), files('out/mega-modify.json'))
add('z3-proofs', 'python3 scripts/z3rule.py out/z3rule.json 15000 ; python3 scripts/z3rule_faults.py out/z3rule-faults.json', None, None, None, files('scripts/z3rule.py', 'scripts/z3rule_faults.py'), files('out/z3rule.json', 'out/z3rule-faults.json'), 'z3 4.12.6')
add('model-self-check', 'python3 scripts/model.py ; python3 scripts/model_faults.py out/model-faults.json', 4143, None, None, files('scripts/model.py', 'scripts/model_faults.py'), files('out/model-faults.json'), 'model.py self test uses random.Random(41)')
add('model-vs-forge', 'python3 scripts/forgevec.py 600 4147 out/snap-interim/run-old0.txt out/snap-interim/run-shufA0.txt out/snap-interim/run-shufC0.txt ; (cd forge && forge test --root .) ; the same with MFAULT=1',
    4147, None, None, files('scripts/forgevec.py', 'forge/src/Harness.sol', 'forge/foundry.toml', '/home/user/v4-core/src/libraries/FullMath.sol'), files('out/forgevec.json', 'out/forgevec-fault.json', 'out/forge-test.log', 'out/forge-test-fault.log'),
    'forge 1.5.1, solc 0.8.26; the census snapshot files named in the command were removed after the final analysis, the same triples are in the R lines of out/run-old0, run-shufA0 and run-shufC0')
add('profile-reads', 'python snippet in the session: web3_clientVersion, eth_getBlockByNumber finalized, eth_getCode, owner(), protocolFeeController() on both networks', None,
    MEGA + ' and ' + MON, {'4326': {'number': prof['4326']['finalized'], 'hash': prof['4326']['hash']}, '143': {'number': prof['143']['finalized'], 'hash': prof['143']['hash']}}, {}, files('out/profile-reads.json', 'raw/code-143.hex', 'raw/code-4326.hex'))
add('monad-pool-logs', 'python3 scripts/monadscan.py https://rpc.monad.xyz 126300000 finalized raw/monad-pool-official.jsonl 6 ; python3 scripts/monadscan.py https://rpc-mainnet.monadinfra.com 126300000 126803473 raw/monad-pool-monadinfra.jsonl 5',
    None, MON + ' and https://rpc-mainnet.monadinfra.com (Monad/0.16.7)', {'number': mb['to'], 'hash': mb['lastHash'], 'tag': 'finalized when read'}, files('scripts/monadscan.py'),
    files('raw/monad-pool-official.jsonl', 'raw/monad-pool-monadinfra.jsonl', 'out/monadscan-official.json', 'out/monadscan-monadinfra.json', 'raw/monad-pool-tail.jsonl', 'out/monadscan-tail.json'))
add('monad-header-bloom', 'python3 scripts/monadbloom.py 126401989 126803473 raw/monad-bloom.txt out/monad-bloom.json 3 ; the test and the planted fault: the same on 126401989 126402988 with and without BLOOMFAULT=1', None,
    'https://rpc.monad.xyz and https://rpc1.monad.xyz (Monad/0.16.7)', {'from': mb['from'], 'firstHash': mb['firstHash'], 'to': mb['to'], 'lastHash': mb['lastHash']}, files('scripts/monadbloom.py', 'scripts/keccak256.c'),
    files('raw/monad-bloom.txt.gz', 'out/monad-bloom.json', 'out/monad-bloom-test.json', 'out/monad-bloom-fault.json', 'raw/monad-bloom-candidates.txt'))
add('monad-candidate-receipts', 'python3 scripts/rroot41.py https://rpc.monad.xyz out/monad-candidates-receipts.json @raw/monad-bloom-candidates.txt ; test and planted fault: out/rroot-test.json, RFAULT=1 out/rroot-fault.json', None, MON,
    'number and hash per block in out/monad-candidates-receipts.json', files('scripts/rroot41.py', 'raw/monad-bloom-candidates.txt'), files('out/monad-candidates-receipts.json', 'out/rroot-test.json', 'out/rroot-fault.json'))
add('monad-second-operators', 'python snippet in the session: 600 header numbers sampled with random.Random(4144) from raw/monad-bloom.txt plus both ends, eth_getBlockByNumber on monadinfra and dRPC', 4144,
    'https://rpc-mainnet.monadinfra.com (Monad/0.16.7), https://monad-mainnet.drpc.org (Geth/v10.0.0/drpc)', None, {}, files('out/monad-bloom-second.json'))
add('monad-pool-state', 'python snippet in the session: extsload of the four state words of the pool at block 126803473 on three endpoints, and eth_getProof', None, MON + ', monadinfra, dRPC', {'number': 126803473, 'hash': mb['lastHash']}, {}, files('out/monad-pool-state.json'))
add('monad-pool-owner-and-token', 'python3 scripts/monadactor.py 0xcbf323be43ef0f3a92ecbc0980f427cba45f0866 126300000 126803473 out/monad-actor.json 6 ; python snippets in the session for name, symbol, decimals, totalSupply, balanceOf, the two transactions and the block times', None, MON,
    {'number': 126803473, 'hash': mb['lastHash']}, files('scripts/monadactor.py'), files('out/monad-actor.json', 'out/monad-pool-token.json'))
add('monad-pool-arithmetic', 'python snippets in the session with tools/opdiff/v4math.py (out/monad-pool-arith.json) ; (cd forge && forge test --root . --match-contract PoolArith)', None, None, None,
    files('forge/test/PoolArith.t.sol', '/home/user/v4-core/src/libraries/SwapMath.sol', '/home/user/v4-core/src/libraries/SqrtPriceMath.sol', '/home/user/v4-core/src/libraries/TickMath.sol', '/home/user/v4-core/research/network-risk/tools/opdiff/v4math.py'),
    files('out/monad-pool-arith.json', 'out/forge-poolarith.log'))
add('monad-all-logs', 'python3 scripts/monadall.py https://rpc.monad.xyz 126727303 126803473 out/monad-all-official.json 6', None, MON, {'to': 126803473, 'hash': mb['lastHash']}, files('scripts/monadall.py'), files('out/monad-all-official.json'))
json.dump({'unit': 'high-throughput', 'written': '2026-11-30', 'workDir': 'research/network-risk/cycles/041/high-throughput.work', 'prereg': files('prereg.json'),
           'notes': ['The clock of this machine read 19:10 to about 21:30 UTC on 2026-11-30 during the work.',
                     'Nothing outside research/network-risk/cycles/041/high-throughput.work and the research file was written. The cargo home of cycle 33 was read through links. git -C /home/user/v4-core status --short lists only untracked files under research/network-risk/cycles/041/.',
                     'Two node processes of cycle 40 (arbitrum-family.work/scripts/run_wasi.js, parent process 1, more than nine hours of CPU each) ran throughout and held about two of the four cores. They were not touched.',
                     'The census was stopped by hand; out/coverage.json lists each run with the build string before and after and the count of validated blocks.',
                     'Census snapshots under out/snap-* were deleted after the analysis; out/run-*/c41.txt.gz hold the same records.'],
           'results': R}, open(os.path.join(W, 'MANIFEST.json'), 'w'), indent=1)
print('manifest entries', len(R), 'missing hashes', sum(1 for e in R for d in (e['inputs'], e['outputs']) for v in d.values() if v is None))
