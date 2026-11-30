"""Measure the harness: for each fault-planted copy of pyevm.py (build/faults, written by make_faults.py) find out
  outside tests:  does a test of the Ethereum project that passes with the real pyevm.py now fail?
                  tried in this order, stopping at the first layer that notices:
                  1. old VM tests (vmtests.py)   2. state test fillers on a fixed subset (statetests.py)
                  3. step comparison with the execution specification on the same subset (stepcompare.py --gasfeed)
  own battery:    do the review's own 185,529 vectors (battery.py and targeted.py), run locally in the faulty copy,
                  give a word that differs from the battery's expected word?
Writes out/fault-matrix.json."""
import json, os, sys, subprocess, concurrent.futures as cf
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..')
faults = json.load(open(os.path.join(W, 'out/faults.json')))
SUBDIRS = ['VMTests/vmArithmeticTest', 'VMTests/vmBitwiseLogicOperation', 'VMTests/vmIOandFlowOperations', 'VMTests/vmLogTest', 'VMTests/vmTests', 'stShift', 'Cancun/stEIP1153_transientStorage',
           'Cancun/stEIP5656_MCOPY', 'Shanghai/stEIP3855_push0', 'stReturnDataTest', 'stStaticFlagEnabled', 'stSelfBalance', 'stStackTests']
idx = json.load(open(os.path.join(W, 'out/fetch-index.json')))
subset = sorted({f"{r['dir']}/{r['base']}" for r in idx if r['http'] == 200 and r['dir'] in SUBDIRS})
os.makedirs(os.path.join(W, 'out/faults'), exist_ok=True)
json.dump(subset, open(os.path.join(W, 'out/faults/subset.json'), 'w'))
def key(r): return (r['dir'], r['file'], r.get('d'), r.get('g'), r.get('v'))
base_vm = {(r['dir'], r['file']): r['status'] for r in json.load(open(os.path.join(W, 'out/vmtests-pyevm.json')))['records']}
base_st = {key(r): r['status'] for r in json.load(open(os.path.join(W, 'out/statetests-pyevm.json')))['records']}
base_sc = {key(r): r['class'] for r in json.load(open(os.path.join(W, 'out/stepcompare-gasfeed.json')))['records']}
def sh(cmd): return subprocess.run(cmd, capture_output=True, text=True)
def layer1(f):
    o = os.path.join(W, f"out/faults/{f['id']}.vmtests.json"); sh([sys.executable, os.path.join(HERE, 'vmtests.py'), '--evm', os.path.join(W, f['file']), '--out', o])
    recs = json.load(open(o))['records']; new = [f"{r['dir']}/{r['file']}" for r in recs if base_vm.get((r['dir'], r['file'])) == 'pass' and r['status'] != 'pass']
    return new
def battery(f):
    o = os.path.join(W, f"out/faults/{f['id']}.battery.json"); sh([sys.executable, os.path.join(HERE, 'battery_local.py'), '--engine', 'pyevm', '--evm', os.path.join(W, f['file']), '--out', o])
    j = json.load(open(o)); return {'mismatches': j['mismatches'], 'byOp': j['mismatchByOp']}
with cf.ThreadPoolExecutor(4) as ex:
    l1 = list(ex.map(layer1, faults)); bat = list(ex.map(battery, faults))
out = []
for f, n1, b in zip(faults, l1, bat):
    rec = {**f, 'ownBattery': b, 'ownBatteryCatches': b['mismatches'] > 0, 'outside': {'oldVmTests': {'newFailures': len(n1), 'first': n1[:5]}}}
    caught = bool(n1); layer = 'old VM tests' if caught else None
    if not caught:
        o = os.path.join(W, f"out/faults/{f['id']}.statetests.json")
        sh([sys.executable, os.path.join(HERE, 'run_all.py'), o, '--evm', os.path.join(W, f['file']), '--files', os.path.join(W, 'out/faults/subset.json'), '--timeout', '120'])
        recs = json.load(open(o))['records']; n2 = [f"{r['dir']}/{r['file']} d{r.get('d')}" for r in recs if base_st.get(key(r)) == 'pass' and r['status'] != 'pass']
        rec['outside']['stateTestFillers'] = {'newFailures': len(n2), 'first': n2[:5]}
        if n2: caught = True; layer = 'state test fillers'
    if not caught:
        o = os.path.join(W, f"out/faults/{f['id']}.stepcompare.json")
        sh([sys.executable, os.path.join(HERE, 'run_step_all.py'), o, '--evm', os.path.join(W, f['file']), '--files', os.path.join(W, 'out/faults/subset.json'), '--gasfeed', '--timeout', '300'])
        recs = json.load(open(o))['records']; n3 = [f"{r['dir']}/{r['file']} d{r.get('d')}" for r in recs if base_sc.get(key(r)) == 'identical' and r['class'] != 'identical']
        rec['outside']['specStepComparison'] = {'newFailures': len(n3), 'first': n3[:5]}
        if n3: caught = True; layer = 'step comparison with the specification'
    rec['outsideCatches'] = caught; rec['outsideLayer'] = layer; out.append(rec)
    print(f['id'], f['opcode'], 'outside:', layer or 'NOT CAUGHT', '| battery:', b['mismatches'], flush=True)
summ = {'faults': len(out), 'outsideCatches': sum(r['outsideCatches'] for r in out), 'ownBatteryCatches': sum(r['ownBatteryCatches'] for r in out),
        'onlyOwnBattery': [r['id'] + ' ' + r['opcode'] for r in out if r['ownBatteryCatches'] and not r['outsideCatches']],
        'onlyOutside': [r['id'] + ' ' + r['opcode'] for r in out if r['outsideCatches'] and not r['ownBatteryCatches']],
        'neither': [r['id'] + ' ' + r['opcode'] for r in out if not r['outsideCatches'] and not r['ownBatteryCatches']], 'subsetFiles': len(subset)}
json.dump({'summary': summ, 'faults': out}, open(os.path.join(W, 'out/fault-matrix.json'), 'w'), indent=1); print(json.dumps(summ, indent=1))
