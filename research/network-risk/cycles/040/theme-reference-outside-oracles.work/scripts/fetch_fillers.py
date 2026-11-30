"""Fetch test fillers (expected storage, written by the Ethereum project's test authors) and the filled
state tests (compiled code, pre-state, transaction data) from raw.githubusercontent.com.
Names come from the jsDelivr flat listing of ethereum/execution-spec-tests@main (dl/index/est-main-flat.json)
and, for the stEIP1153 fillers that the listing no longer holds, from the numbered names of that directory.
Everything lands under dl/ and is recorded with status and sha256 in out/fetch-index.json."""
import json, os, sys, hashlib, subprocess, urllib.parse, concurrent.futures as cf
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..')
RAW = 'https://raw.githubusercontent.com/'
LEG = RAW + 'ethereum/legacytests/master/'
EST = RAW + 'ethereum/execution-spec-tests/main/tests/static/state_tests/'
DIRS = ['VMTests/vmArithmeticTest', 'VMTests/vmBitwiseLogicOperation', 'VMTests/vmIOandFlowOperations', 'VMTests/vmLogTest', 'VMTests/vmTests',
        'Cancun/stEIP1153_transientStorage', 'Cancun/stEIP5656_MCOPY', 'Shanghai/stEIP3855_push0', 'stShift', 'stRevertTest', 'stCallCodes',
        'stReturnDataTest', 'stSStoreTest', 'stStaticCall', 'stMemoryTest', 'stStackTests', 'stSelfBalance', 'stStaticFlagEnabled', 'stSLoadTest']
LEGDIR = {'Cancun/stEIP1153_transientStorage': 'Cancun/stEIP1153-transientStorage', 'Cancun/stEIP5656_MCOPY': 'Cancun/stEIP5656-MCOPY',
          'Shanghai/stEIP3855_push0': 'Shanghai/stEIP3855-push0'}
EXTRA_1153 = ['01_tloadBeginningTxn', '02_tloadAfterTstore', '03_tloadAfterStoreIs0', '04_tloadAfterCall', '05_tloadReentrancy', '06_tstoreInReentrancyCall',
              '07_tloadAfterReentrancyStore', '08_revertUndoesTransientStore', '09_revertUndoesAll', '10_revertUndoesStoreAfterReturn', '11_tstoreDelegateCall',
              '12_tloadDelegateCall', '13_tloadStaticCall', '14_revertAfterNestedStaticcall', '15_tstoreCannotBeDosd', '16_tloadGas', '17_tstoreGas',
              '18_tloadAfterStore', '19_oogUndoesTransientStore', '20_oogUndoesTransientStoreInCall', '21_tstoreCannotBeDosdOOO', 'transStorageOK', 'transStorageReset']

def q(p): return urllib.parse.quote(p, safe='/')

def get(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0: return 200
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    r = subprocess.run(['curl', '-s', '-o', dest + '.part', '-w', '%{http_code}', '--max-time', '60', '--retry', '2', url], capture_output=True, text=True)
    code = int(r.stdout.strip() or 0)
    if code == 200: os.replace(dest + '.part', dest)
    else:
        if os.path.exists(dest + '.part'): os.remove(dest + '.part')
    return code

def main():
    listing = [f['name'] for f in json.load(open(os.path.join(W, 'dl/index/est-main-flat.json')))['files']]
    items = []  # (dir, base, ext)
    for d in DIRS:
        pre = '/tests/static/state_tests/' + d + '/'
        for f in listing:
            if f.startswith(pre) and (f.endswith('Filler.yml') or f.endswith('Filler.json')) and '/' not in f[len(pre):]:
                fn = f[len(pre):]; ext = fn.rsplit('.', 1)[1]; base = fn[:-len('Filler.' + ext)]
                items.append((d, base, ext, 'listing'))
    have = {(d, b) for d, b, _, _ in items}
    for b in EXTRA_1153:
        if ('Cancun/stEIP1153_transientStorage', b) not in have: items.append(('Cancun/stEIP1153_transientStorage', b, 'yml', 'name from memory'))
    jobs = []
    for d, base, ext, src in items:
        ld = LEGDIR.get(d, d)
        jobs.append((d, base, 'filler-legacy', LEG + 'src/LegacyTests/Cancun/GeneralStateTestsFiller/' + q(f'{ld}/{base}Filler.{ext}'), os.path.join(W, 'dl/legacytests/filler', ld, f'{base}Filler.{ext}'), src))
        jobs.append((d, base, 'filled-legacy', LEG + 'Cancun/GeneralStateTests/' + q(f'{ld}/{base}.json'), os.path.join(W, 'dl/legacytests/filled', ld, f'{base}.json'), src))
        if src == 'listing':
            jobs.append((d, base, 'filler-est', EST + q(f'{d}/{base}Filler.{ext}'), os.path.join(W, 'dl/est/filler', d, f'{base}Filler.{ext}'), src))
    out = []
    with cf.ThreadPoolExecutor(12) as ex:
        res = list(ex.map(lambda j: get(j[3], j[4]), jobs))
    for j, code in zip(jobs, res):
        rec = {'dir': j[0], 'base': j[1], 'kind': j[2], 'url': j[3], 'path': os.path.relpath(j[4], W), 'nameFrom': j[5], 'http': code}
        if code == 200: rec['sha256'] = hashlib.sha256(open(j[4], 'rb').read()).hexdigest()
        out.append(rec)
    json.dump(out, open(os.path.join(W, 'out/fetch-index.json'), 'w'), indent=0)
    import collections
    c = collections.Counter((r['kind'], r['http']) for r in out); print(sorted(c.items()))
    for r in out:
        if r['http'] != 200 and r['kind'] != 'filler-est': print(r['http'], r['kind'], r['dir'], r['base'])

main()
