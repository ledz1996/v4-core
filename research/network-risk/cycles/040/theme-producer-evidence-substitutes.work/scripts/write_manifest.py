"""Writes MANIFEST.json: for each result the command, seed, endpoint with the build string it reported, block number and hash, and
the sha256 of every input and output file. Run from the work directory."""
import json, hashlib, os, glob
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = '/home/user/v4-core/research/network-risk/'
C33 = R + 'cycles/033/theme-closed-producer-operand-census.work/'
def sha(p):
    p2 = p if p.startswith('/') else os.path.join(W, p)
    if not os.path.exists(p2): return 'missing'
    if os.path.isdir(p2):
        h = hashlib.sha256()
        for f in sorted(os.listdir(p2)): h.update(f.encode()); h.update(open(os.path.join(p2, f), 'rb').read())
        return 'dir:' + h.hexdigest()
    h = hashlib.sha256()
    with open(p2, 'rb') as f:
        for ch in iter(lambda: f.read(1 << 20), b''): h.update(ch)
    return h.hexdigest()
def F(*ps): return {p.replace(R, 'research/network-risk/'): sha(p) for p in ps}
def J(p): return json.load(open(os.path.join(W, p)))
MEGA = 'https://mainnet.megaeth.com/rpc (mega-reth/v2.3.1-4499c42@mnet-ash-rpc-2)'
HL1 = 'https://rpc.hyperlend.finance/archive (reth/v0.1.0-b92ad36/x86_64-unknown-linux-gnu)'; HL2 = 'https://rpc.purroofgroup.com (reth/v0.1.0-f0cad31/x86_64-unknown-linux-gnu)'
HLO = 'https://rpc.hyperliquid.xyz/evm (hyperliquid evm Mainnet)'
res = []
def add(id, command, seed, endpoint, block, inputs, outputs, note=None):
    e = {'id': id, 'command': command, 'seed': seed, 'endpoint': endpoint, 'block': block, 'inputs': F(*inputs), 'outputs': F(*outputs)}
    if note: e['note'] = note
    res.append(e)
add('versions', 'python3 (inline) web3_clientVersion and eth_blockNumber on the 21 endpoints of state/networks.json', None, 'all 21 endpoints, strings in the output file', 'latest at 2026-11-30 11:56 UTC', [R + 'state/networks.json'], ['raw/versions-start.json'])
add('anchor-selftest', 'python3 research/network-risk/tools/opdiff/anchor.py selftest', None, None, None, [R + 'tools/opdiff/anchor.py'], [], 'printed: selftest OK')
add('literal-sites-method1', 'python3 scripts/litsites.py ../../../build/PoolManager.json', None, None, None, [R + 'build/PoolManager.json', 'scripts/litsites.py'], [], '13 MULMOD, 10 with a block constant operand')
add('literal-sites-method2', 'python3 scripts/cmp12.py ../../../build/PoolManager.json ; FAULT=1 python3 scripts/cmp12.py ../../../build/PoolManager.json', None, None, None, [R + 'build/PoolManager.json', 'scripts/litsites2.js', 'scripts/cmp12.py'], [], '0 differences; 8 with the planted fault')
for n in ('pm911', 'pmnew', 'newest20k', 'pmrest'):
    add('mega-census-c33-' + n, "zcat <census> | awk '$2==9' | python3 scripts/census_mulmod.py out/c33-%s-mulmod.json %s ; zcat <census> | python3 scripts/census_pm_addr.py out/c33-%s-pmaddr.json %s 0xacb7e78fa05d562e0a5d3089ec896d57d057d38e ; zcat <census> | grep -F -f raw/mega-window-addrs.txt | python3 scripts/census_addr_pcs.py out/c33-%s-win.json %s raw/mega-window-addrs.txt" % (n, n, n, n, n, n),
        None, MEGA + ' at the time of the cycle 33 run, client-before.json of the run', 'block lists of the cycle 33 runs, hashes per block in results.jsonl',
        [C33 + 'runs/%s/census.txt.gz' % n, C33 + 'runs/%s/results.jsonl' % n], ['out/c33-%s-mulmod.json' % n, 'out/c33-%s-pmaddr.json' % n, 'out/c33-%s-win.json' % n], 'inherited census files of cycle 33, read as a stream; re-derived on new blocks by mega-validator-new')
m = J('raw/mega-pm-new.meta.json')
add('mega-pm-logs-new', 'python3 scripts/megalogs.py https://mainnet.megaeth.com/rpc 0xacb7e78fa05d562e0a5d3089ec896d57d057d38e 32987130 raw/mega-pm-new', None, MEGA, '%d %s' % (m['head'], m['headHash']), ['scripts/megalogs.py'], ['raw/mega-pm-new.logs.json', 'raw/mega-pm-new.blocks.txt', 'raw/mega-pm-new.meta.json'])
add('mega-validator-new', 'scripts/runval.sh pmnew40 raw/mega-pm-new.blocks.txt', None, MEGA, '522 blocks 32,988,602 to 33,234,996, hash per block in results.jsonl',
    ['raw/mega-pm-new.blocks.txt', C33 + 'build/target/release/stateless-validator', C33 + 'build/sv-census/test_data/mainnet/genesis.json'], ['out/val-pmnew40/results.jsonl', 'out/val-pmnew40/census.txt.gz', 'out/c40-pmnew40-mulmod.json', 'out/c40-pmnew40-pmaddr.json', 'out/c40-pmnew40-win.json'])
c = J('raw/code-4326.meta.json')
add('mega-code', 'python3 scripts/fetch_code.py 4326 https://mainnet.megaeth.com/rpc raw/mega-addresses.txt', None, MEGA, '%d %s' % (c['block'], c['blockHash']), ['raw/mega-addresses.txt'], ['raw/code-4326', 'raw/code-4326.meta.json'])
add('mega-classify', 'python3 scripts/mega_merge.py out/mega-sites.json out/c33-pm911-mulmod.json out/c33-pmnew-mulmod.json out/c33-newest20k-mulmod.json out/c33-pmrest-mulmod.json out/c40-pmnew40-mulmod.json ; node scripts/litsites2.js --dir raw/code-4326 out/mega-js.jsonl ; python3 scripts/classify.py 4326 out/mega-sites.json out/mega-js.jsonl out/mega-classified.json',
    None, None, None, ['scripts/classify.py', 'scripts/mega_merge.py', 'scripts/litsites.py', 'scripts/litsites2.js'], ['out/mega-sites.json', 'out/mega-js.jsonl', 'out/mega-classified.json', 'out/mega-validated-count.json'])
add('mega-classify-planted-fault', 'FAULT_OP=0x62 python3 scripts/classify.py 4326 out/mega-sites.json out/mega-js.jsonl out/mega-classified-fault62.json', None, None, None, ['out/mega-sites.json'], ['out/mega-classified-fault62.json'], 'PUSH3 read as a stack operand in method 1: the 10^6 count goes from 171 to 0 and methodsDisagree goes from 0 to 1')
add('mega-windows', 'python3 scripts/windows.py 4326 0xacb7e78fa05d562e0a5d3089ec896d57d057d38e out/mega-windows.json', None, None, None, ['raw/code-4326', R + 'build/PoolManager.json'], ['out/mega-windows.json', 'out/mega-win-records.json', 'out/mega-pm-records.json'])
m2 = J('raw/mega-pm2.meta.json')
add('mega-second-deployment-logs', 'python3 scripts/megalogs.py https://mainnet.megaeth.com/rpc 0x58dd83c317b03e6ebd72c3e912adf60a8e97aa95 0 raw/mega-pm2 2000000', None, MEGA, '%d %s' % (m2['head'], m2['headHash']), [], ['raw/mega-pm2.logs.json', 'raw/mega-pm2.meta.json'])
add('mega-second-provider', 'python3 scripts/mega_hdr2.py out/mega-hdr2-new.json https://rpc-megaeth-mainnet.globalstake.io out/val-pmnew40/results.jsonl ; python3 scripts/mega_hdr2.py out/mega-hdr2-literal.json https://rpc-megaeth-mainnet.globalstake.io <c33 results> --only=22671501,26591365,23337415,31248965,26763404,18189931,22597072',
    None, 'https://rpc-megaeth-mainnet.globalstake.io (mega-reth/v2.2.1-7d0dbf3@GS-Prod-TYO-VM1 and VM4)', '529 blocks, hashes in the inputs', ['out/val-pmnew40/results.jsonl'], ['out/mega-hdr2-new.json', 'out/mega-hdr2-literal.json'])
add('validator-plant-build', 'cd build/sv-census && CARGO_HOME=$PWD/../cargohome CARGO_TARGET_DIR=$PWD/../target cargo build --release --offline --locked -p stateless-validator', None, None, None,
    ['build/revm-interpreter/src/census.rs', 'build/revm-interpreter/src/instructions/arithmetic.rs', 'build/sv-census/Cargo.lock'], ['build/target/release/stateless-validator', 'build/stateless-validator.bit0', 'build/build.log', 'build/build2.log'],
    'source of the public validator at commit e1618ed7f8b6d57d845a355cc3b98d0d35fd80a8 with the cycle 33 census hook and this cycle\'s site plant switch; registry and git sources read through links to the cycle 33 cargo home')
add('validator-plant-matrix', 'scripts/plantrun.sh <name> <block> [addr:pc] [bit0|zero|ones] (the loops are in the shell history of MANIFEST entry order: 7 controls, 8 sites x 3 modes, 18 blocks x ones)', None, MEGA, 'blocks 18189931, 22597072, 22671501 and the 18 blocks of raw/q96-wide-blocks.txt, hash per block in out/plant/<name>/results.jsonl',
    ['scripts/plantrun.sh', 'raw/q96-wide-blocks.txt', 'build/target/release/stateless-validator'], ['out/plant/summary.txt', 'out/plant-summary.json'])
for n, spec in (('hl-pm', 'raw/hl-pm-blocks-c33.txt'), ('hl-new', '52626714:52646713 (stopped by DEADLINE_S=1500 after 13,100 blocks, 52,626,714 to 52,639,813)')):
    s = J('out/%s.state.json' % n)
    add('hyperevm-trace-' + n, 'python3 scripts/hl_lit.py %s %s 2|3 false https://rpc.hyperlend.finance/archive https://rpc.purroofgroup.com' % (n, spec), None, HL1 + ' and ' + HL2 + ', bracketed per 50 blocks in the state file',
        '%d blocks, hash and receiptsRoot per block in the state file' % len(s['done']), ['scripts/hl_lit.py', 'scripts/lit_tracer.js'] + (['raw/hl-pm-blocks-c33.txt'] if n == 'hl-pm' else []), ['out/%s.state.json' % n])
c = J('raw/code-999.meta.json')
add('hyperevm-code', 'python3 scripts/fetch_code.py 999 https://rpc.hyperlend.finance/archive raw/hl-addresses.txt', None, HL1, '%d %s (second batch; the first batch was read at block 52646802)' % (c['block'], c['blockHash']), ['raw/hl-addresses.txt'], ['raw/code-999', 'raw/code-999.meta.json'])
add('hyperevm-classify', 'node scripts/litsites2.js --dir raw/code-999 out/hl-js.jsonl ; python3 scripts/hl_classify.py out/hl-classified.json out/hl-js.jsonl out/hl-pm.state.json out/hl-new.state.json ; python3 scripts/windows.py 999 0x12d4fd9c5dedd00ab8a0bce2cf0167bbf94b6b1f out/hl-windows.json',
    None, None, None, ['scripts/hl_classify.py', 'out/hl-pm.state.json', 'out/hl-new.state.json'], ['out/hl-js.jsonl', 'out/hl-classified.json', 'out/hl-pm-classified.json', 'out/hl-windows.json'])
add('hyperevm-tracer-planted-fault', 'python3 scripts/hl_lit.py hl-plant-off raw/hl-plant-blocks.txt 2 false <replicas> ; python3 scripts/hl_lit.py hl-plant-on raw/hl-plant-blocks.txt 2 true <replicas> ; python3 scripts/hl_classify.py out/hl-plant-on-classified.json out/hl-js.jsonl out/hl-plant-on.state.json',
    None, HL1 + ' and ' + HL2, '150 blocks of raw/hl-plant-blocks.txt', ['raw/hl-plant-blocks.txt'], ['out/hl-plant-off.state.json', 'out/hl-plant-on.state.json', 'out/hl-plant-on-classified.json', 'out/hl-plant-off-classified.json'], 'PUSH32 tagged as a stack operand: 142 literal runs become 0, and 54 records disagree with the static methods')
add('hyperevm-header-check', 'python3 scripts/hl_hdrcheck.py out/hl-hdrcheck-pm.json 40 400 out/hl-pm.state.json --must=$(cat raw/hl-must.txt) ; python3 scripts/hl_hdrcheck.py out/hl-hdrcheck-new.json 41 300 out/hl-new.state.json --must=$(cat raw/hl-must2.txt)', '40 and 41 (random.Random)', HLO, '411 and 301 blocks',
    ['out/hl-pm.state.json', 'out/hl-new.state.json', 'raw/hl-must.txt', 'raw/hl-must2.txt'], ['out/hl-hdrcheck-pm.json', 'out/hl-hdrcheck-new.json'])
p = J('out/hl-pm-new-pcs.json')
add('hyperevm-pm-new-pcs', 'python3 scripts/pm_pcs.py 52363133 out/hl-pm-new-pcs.json ; inline comparison of the 64 headers with the official endpoint', None, HL1 + ' ; ' + HLO, '64 blocks 52,388,737 to 52,626,599, head %d' % p['head'], ['scripts/pm_pcs.py'], ['out/hl-pm-new-pcs.json', 'out/hl-pm-new-hdr.json'])
add('hyperevm-high-price-swaps', 'python3 scripts/hi_trace.py 999 out/donate-999-replica.json https://rpc.hyperlend.finance/archive out/hi-trace-999.json ; python3 scripts/hi_trace.py 4217 out/donate-4217-w.json https://rpc.mainnet.tempo.xyz out/hi-trace-4217.json', None, HL1 + ' ; https://rpc.mainnet.tempo.xyz (tempo/v1.19.2-c0c9372, JS Tracer is not enabled)', 'transactions listed in the outputs', ['out/donate-999-replica.json', 'out/donate-4217-w.json'], ['out/hi-trace-999.json', 'out/hi-trace-4217.json'])
for f in sorted(glob.glob(os.path.join(W, 'out', 'donate-*.json'))):
    b = os.path.basename(f)
    if b.startswith('donate-word') or b.startswith('donate-confirm') or b.startswith('donate-table'): continue
    j = json.load(open(f))
    env = ('WIDE=1 ' if 'swapLogs' in j else '') + ('TAG=%s ' % b[len('donate-%d' % j['chainId']):-5] if b != 'donate-%d.json' % j['chainId'] else '')
    add('donate-scan-' + b[7:-5], env + 'python3 scripts/donate_scan.py %d %s  (env DEADLINE_S, RNG, LO as recorded in the log files out/donate-*.log)' % (j['chainId'], j['url']), None, '%s (%s)' % (j['url'], j.get('before')),
        '%s %s, read down to block %s, complete %s' % (j.get('head'), j.get('headHash'), j.get('lowestBlockRead'), j.get('complete')), ['scripts/donate_scan.py'], ['out/' + b])
add('donate-table', 'inline python (in the session) over out/donate-*.json and out/donate-confirm.json: per network the scan with the most Donate logs', None, None, None, ['out/donate-confirm.json'], ['out/donate-table.json'])
add('research-file', 'python3 scripts/build_research.py', None, None, None, ['scripts/build_research.py'], ['/home/user/v4-core/research/network-risk/cycles/040/theme-producer-evidence-substitutes.research.json'])
add('donate-second-provider', 'python3 scripts/donate_confirm.py out/donate-confirm.json', None, 'second providers and their build strings in the output file', 'one Donate transaction per network, block hash in the output', ['scripts/donate_confirm.py'], ['out/donate-confirm.json'])
add('donate-words', 'python3 scripts/donate_word.py 99901 3 ; python3 scripts/donate_word_arc.py', None, 'https://rpc.elysium.kinetiq.xyz (nitro/vlocal+unknown-unknown/linux-amd64/go1.25.12) ; https://rpc.mainnet.arc.io (arc/v1)', 'blocks and hashes in the outputs', ['scripts/donate_word.py', 'scripts/donate_word_arc.py', R + 'tools/opdiff/anchor.py'], ['out/donate-word-99901.json', 'out/donate-word-5042.json'])
r2 = J('out/canary-route2.json')
add('canary-route1', 'node scripts/canary.js > out/canary-route1.json', None, None, None, ['scripts/canary.js'], ['out/canary-route1.json'])
add('canary-route2', 'python3 scripts/canary_sim.py out/canary-route2.json', None, '; '.join('%s (%s)' % (a['url'], a.get('before')) for a in r2['answers']), '; '.join('%s %s %s' % (a['chainId'], a.get('block'), a.get('blockHash')) for a in r2['answers']), ['scripts/canary_sim.py', R + 'tools/opdiff/pmdiff.py', 'out/canary-route1.json'], ['out/canary-route2.json'])
add('canary-named-pools', 'python3 research/network-risk/cycles/039/theme-never-run-sites-shared-balance.work/scripts/reach39.py 4326 out/reach-4326.json ; same with 999 ; node scripts/canary_named.js', None, MEGA + ' ; https://rpc-megaeth-mainnet.globalstake.io ; ' + HLO + ' ; ' + HL1 + ' ; ' + HL2, 'latest at the time of the call (the reach script does not pin a block)',
    [R + 'cycles/039/theme-never-run-sites-shared-balance.work/scripts/reach39.py', 'scripts/canary_named.js'], ['out/reach-4326.json', 'out/reach-999.json', 'out/canary-named.json'])
add('other-deployments', 'python3 scripts/otherdeploy.py out/otherdeploy.json', None, 'five endpoints, build strings and blocks in the output', 'latest, hashes in the output', ['scripts/otherdeploy.py'], ['out/otherdeploy.json'])
add('validator-readme', 'curl https://raw.githubusercontent.com/megaeth-labs/stateless-validator/e1618ed7f8b6d57d845a355cc3b98d0d35fd80a8/README.md ; curl https://raw.githubusercontent.com/hl-archive-node/nanoreth/{f0cad31,b92ad36}/src/node/consensus/reth_copy.rs', None, None, None, [], ['dl/sv/README.md', 'dl/nanoreth/reth_copy-f0cad31.rs', 'dl/nanoreth/reth_copy-b92ad36.rs'])
json.dump({'unit': 'theme-producer-evidence-substitutes', 'written': '2026-11-30', 'workDir': 'research/network-risk/cycles/040/theme-producer-evidence-substitutes.work', 'prereg': F('prereg.json'), 'notes': ['A read-only git status and git log in research/network-risk/cycles/033/theme-closed-producer-operand-census.work/build/sv-census (to read the commit of the validator source) refreshed the index file of that nested repository. No tracked file there changed. Nothing else outside this work directory and the research file was written.', 'Build intermediates under build/target were deleted after the runs to free disk; the two validator binaries are kept and their hashes are listed.', 'The clock of this machine read 11:56 to 13:00 UTC on 2026-11-30 during the work.'], 'results': res}, open(os.path.join(W, 'MANIFEST.json'), 'w'), indent=1)
print(len(res), 'entries', sum(1 for e in res for v in list(e['inputs'].values()) + list(e['outputs'].values()) if v == 'missing'), 'missing')
for e in res:
    for k, v in list(e['inputs'].items()) + list(e['outputs'].items()):
        if v == 'missing': print('missing', e['id'], k)
