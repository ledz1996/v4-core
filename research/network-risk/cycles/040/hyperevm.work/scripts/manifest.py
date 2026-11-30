"""Write MANIFEST.json: command, seed, endpoint with build string, block and hash, and sha256 of inputs and outputs.
Directories with thousands of files are listed in out/files.sha256 and enter the manifest as one digest of that list."""
import hashlib, json, os, glob
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
def dirdigest(d):
    lines = []
    for fn in sorted(os.listdir(d)):
        p = os.path.join(d, fn)
        if os.path.isfile(p): lines.append(f'{sha(p)}  {p}')
    return lines
big = {}
allines = []
for d in ('raw/trace', 'raw/trace-B', 'raw/trace-M', 'raw/trace-extra', 'raw/blocks-O'):
    if os.path.isdir(d):
        ls = dirdigest(d); allines += ls
        big[d] = {'files': len(ls), 'sha256OfList': hashlib.sha256('\n'.join(ls).encode()).hexdigest()}
open('out/files.sha256', 'w').write('\n'.join(allines) + '\n')
def fl(paths):
    out = {}
    for p in paths:
        for q in sorted(glob.glob(p)):
            if os.path.isfile(q): out[q] = sha(q)
            elif q in big: out[q + '/'] = big[q]
    return out
EP = {'O': 'https://rpc.hyperliquid.xyz/evm', 'A': 'https://rpc.hyperlend.finance/archive', 'B': 'https://rpc.purroofgroup.com'}
BUILD = {'O': 'hyperliquid evm Mainnet', 'A': 'reth/v0.1.0-b92ad36/x86_64-unknown-linux-gnu', 'B': 'reth/v0.1.0-f0cad31/x86_64-unknown-linux-gnu'}
PINH = '0x36f9a6657670e36deb0181780ac6c9beac1474333caa12808ddba9f7264f180e'
def R(id, command, seed, eps, inputs, outputs, note='', block=52640000, bh=PINH):
    return {'id': id, 'command': command, 'seed': seed, 'endpoint': '; '.join(f'{EP.get(e, e)} ({BUILD.get(e, "hyperliquid evm Mainnet")})' for e in eps), 'block': block, 'blockHash': bh,
            'inputs': fl(inputs), 'outputs': fl(outputs), 'note': note}
results = [
 R('pm-logs', 'python3 scripts/getlogs.py', None, 'AB', ['scripts/getlogs.py', 'scripts/rpc.py'], ['raw/pmlogs-A.json', 'raw/pmlogs-B.json'], 'eth_getLogs for the PoolManager, blocks 45,998,000 to the pin, 100,000 blocks per request. Both replicas return the same 5,656 logs.'),
 R('traces', 'python3 scripts/trace_all.py A 4 && python3 scripts/trace_all.py B 4 && python3 scripts/trace_ab.py', None, 'AB', ['scripts/ctrace.js', 'scripts/trace_all.py', 'scripts/trace_ab.py', 'raw/pmlogs-A.json'], ['raw/trace', 'raw/trace-index-A.json', 'raw/trace-index-B.json', 'raw/trace-B', 'raw/trace-M', 'raw/trace-extra', 'out/trace-AB-compare.json'],
   'debug_traceTransaction with the JS tracer scripts/ctrace.js for 2,903 transactions. raw/trace holds the replica A traces, raw/trace-B the 11 replica B traces whose digest differs, raw/trace-M those 11 merged (B step list with the exit flags of A). scripts/trace_ab.py makes the comparison and the merge.'),
 R('blocks-official', 'python3 scripts/get_blocks.py O 2', None, 'O', ['scripts/get_blocks.py'], ['raw/blocks-O'], 'eth_getBlockByNumber (full transactions) and eth_getBlockReceipts for the 2,470 blocks with a PoolManager log, blocks 45,998,366 to 52,626,599.'),
 R('roots-python', 'python3 scripts/roots.py O', None, 'O', ['scripts/roots.py', 'scripts/keccak.py', 'raw/blocks-O'], ['out/roots-O.json'], 'Header hash from RLP, receipts root from receipts with the bloom rebuilt from logs, header bloom and gas used.'),
 R('roots-go', 'cd scripts/goroots && go build -o /tmp/goroots . && cd ../.. && /tmp/goroots raw/blocks-O out/roots-go-O.json', None, 'O', ['scripts/goroots/main.go', 'scripts/goroots/go.mod', 'raw/blocks-O'], ['out/roots-go-O.json'], 'Second implementation, go1.24 standard library only.'),
 R('taint', 'python3 scripts/analyze.py out/taint && python3 scripts/tables.py', None, 'AB', ['scripts/analyze.py', 'scripts/taint.py', 'scripts/slots.py', 'scripts/keccak.py', 'scripts/tables.py', 'raw/trace', 'raw/trace-M', 'raw/trace-extra', 'out/known-touch.json', 'raw/pmlogs-A.json'],
   ['out/taint-versions.json', 'out/taint-summary.json', 'out/taint-txinfo.json', 'out/result.json'], 'Offline, no endpoint. Deterministic. Replays 2,903 transactions with a PoolManager log and the 3 successful transactions of out/known-touch.json; run known-contracts before it, or set NO_EXTRA=1 for the 2,903 alone (the classes are the same).'),
 R('official-vs-replica', 'python3 scripts/official_vs_replica.py', None, 'OAB', ['scripts/official_vs_replica.py', 'raw/blocks-O', 'raw/pmlogs-A.json', 'raw/pmlogs-B.json', 'out/taint-txinfo.json'], ['out/official-vs-replica.json']),
 R('storage', 'python3 scripts/storage_cmp.py && python3 scripts/storage_cmp2.py', 40, ['O', 'A', 'B', 'https://rpc.hypurrscan.io', 'https://hyperliquid-json-rpc.stakely.io'], ['scripts/storage_cmp.py', 'scripts/storage_cmp2.py', 'out/taint-versions.json'],
   ['raw/storage-O-52640000.json', 'raw/storage-A-52640000.json', 'raw/storage-B-52640000.json', 'raw/storage-hypurrscan-latest.json', 'raw/storage-stakely-latest.json', 'out/storage_cmp.json', 'out/storage_cmp2.json'],
   'Replicas answer at the pin. The official endpoint and the two other hl-node hosts ignore the block parameter and answer at latest (heads 52,640,5xx to 52,642,8xx); no PoolManager log exists between the pin and block 52,642,799 on replica A. Seed 40 draws the 400 slots of the direct eth_getStorageAt sample.'),
 R('perturb', 'python3 scripts/perturb.py 12 40 && python3 scripts/perturb.py 20 41 && python3 scripts/perturb_combine.py', '40 and 41', 'AB', ['scripts/perturb.py', 'scripts/perturb_combine.py', 'out/taint-versions.json', 'out/taint-txinfo.json'], ['out/perturb-40.json', 'out/perturb-40-summary.json', 'out/perturb-41.json', 'out/perturb-41-summary.json', 'out/perturb-combined.json'],
   'debug_traceCallMany with transactionIndex and a stateDiff override, jobs alternate between the two replicas. Each job runs at the block of the mined transaction it re-executes, not at the pin.'),
 R('value', 'python3 scripts/value.py', None, 'OA', ['scripts/value.py', 'out/taint-versions.json', 'raw/pmlogs-A.json'], ['out/value.json']),
 R('touch-census', 'python3 scripts/touch_census.py pm && python3 scripts/touch_census.py random 6000 40 && python3 scripts/touch_detail.py (the last again after known-contracts, to fetch raw/trace-extra)', 40, 'AB', ['scripts/touch_census.py', 'scripts/touch_detail.py'], ['out/touch-pm.json', 'out/touch-pm-detail.json', 'out/touch-random-6000-40.json'], 'debug_traceBlockByNumber with an enter and exit only tracer.'),
 R('known-contracts', 'python3 scripts/known_contracts.py && python3 scripts/known_touch.py', 40, 'AB', ['scripts/known_contracts.py', 'scripts/known_touch.py', 'out/pm-callers.json'], ['out/known-contracts.json', 'out/known-touch.json']),
 R('selftest', 'sh scripts/selftest_all.sh <scratch dir>; python3 scripts/selftest.py <scratch dir> pmflip <n> for n in 5 33 700 1500 2500 2902; python3 scripts/plant_roots.py', 40, [], ['scripts/selftest.py', 'scripts/selftest_all.sh', 'scripts/plant_roots.py'], ['out/selftest-*.json', 'out/selftest.log', 'out/selftest2.log'], 'Offline. Seed 40 draws the 12 dropped transactions and the 55 receipt faults. The taint and drop trials were run on the 2,903 transactions before the 3 extra transactions were added; set NO_EXTRA=1 to repeat them exactly.'),
 R('source', 'curl https://raw.githubusercontent.com/hl-archive-node/nanoreth/<commit>/<path> for commits b92ad36 and f0cad31', None, [], [], ['src/nanoreth-b92ad36/*', 'src/nanoreth-f0cad31/*'], 'Files are stored with / replaced by _.'),
 R('assemble', 'python3 scripts/manifest.py && python3 scripts/write_research.py && python3 research/network-risk/tools/validate.py research research/network-risk/cycles/040/hyperevm.research.json (the last from the repository root)', None, [], ['scripts/write_research.py', 'scripts/manifest.py', 'out/result.json', 'out/perturb-combined.json', 'out/known-touch.json', 'out/taint-summary.json', 'prereg.json'], [], 'Offline. Writes ../hyperevm.research.json.'),
 R('parity', 'python3 scripts/parity.py', None, ['O', 'A', 'B', 'https://rpc.hypurrscan.io', 'https://hyperliquid-json-rpc.stakely.io'], ['scripts/parity.py', '../../../../../out/PoolManager.sol/PoolManager.json'], ['out/parity.json'], 'Read at latest, heads 52,644,889 to 52,644,899.', block=52644889, bh='not recorded'),
]
m = {'unit': 'hyperevm', 'cycle': 40, 'date': '2026-11-30', 'workDir': 'research/network-risk/cycles/040/hyperevm.work',
     'tools': {'python': os.popen('python3 --version').read().strip(), 'go': os.popen('go version').read().strip()},
     'endpoints': {k: {'url': EP[k], 'build': BUILD[k]} for k in EP}, 'pin': {'block': 52640000, 'hash': PINH, 'servedBy': 'official endpoint and both replicas'},
     'prereg': {'prereg.json': sha('prereg.json')}, 'fileListDigest': {'out/files.sha256': sha('out/files.sha256')}, 'results': results}
json.dump(m, open('MANIFEST.json', 'w'), indent=1)
print('results', len(results), 'files listed', len(allines))
