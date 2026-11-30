"""Assemble out/reference-oracle.json (and the summary used in the research file) from the result files of this unit:
census.json, vmtests-pyevm.json, statetests-pyevm.json, statetests-spec.json, stepcompare-gasfeed.json (+ addendum),
triage.json, battery-local-spec.json, fault-matrix.json, v4math-vectors.json, v4math-faults.json."""
import json, os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(W, '..', '..', '..', 'tools', 'opdiff'))
from pyevm import NAMES
L = lambda n: json.load(open(os.path.join(W, 'out', n)))
census = L('census.json'); vm = L('vmtests-pyevm.json'); st = L('statetests-pyevm.json'); sp = L('statetests-spec.json'); sc = L('stepcompare-gasfeed.json'); add = L('stepcompare-gasfeed-addendum.json')
tri = L('triage.json'); bs = L('battery-local-spec.json'); fm = L('fault-matrix.json'); vv = L('v4math-vectors.json'); vf = L('v4math-faults.json')
vmc = collections.Counter(); stc = collections.Counter()
for r in vm['records']:
    if r['status'] == 'pass':
        for o in r.get('ops', []): vmc[NAMES.get(o, hex(o))] += 1
for r in st['records']:
    if r['status'] == 'pass':
        for o in r.get('ops', []): stc[NAMES.get(o, hex(o))] += 1
BAT = {'KECCAK256': 'KECCAK', 'CALLDATALOAD': 'CDLOAD'}
faults = collections.defaultdict(list)
for f in fm['faults']: faults[f['opcode']].append({'id': f['id'], 'fault': f['fault'], 'outsideTestsCatch': f['outsideCatches'], 'layer': f['outsideLayer'], 'ownBatteryCatches': f['ownBatteryCatches']})
passed = []; none = []
for name, count in census['counts'].items():
    po = dict(sc['perOpcode'].get(name, {'checkedExecutions': 0, 'identicalCases': 0}))
    if name == 'INVALID': po['checkedExecutions'] += add['perOpcode'].get('INVALID', {}).get('checkedExecutions', 0)
    bn = BAT.get(name, name); bv = bs['perOp'].get(bn, 0)
    ent = {'opcode': name, 'occurrencesInRuntime': count, 'oldVmTestsPassed': vmc.get(name, 0), 'stateTestCasesEqualToFiller': stc.get(name, 0),
           'executionsCheckedStepByStepAgainstSpecification': po['checkedExecutions'], 'stateTestCasesIdenticalToSpecification': po['identicalCases'],
           'reviewBatteryVectorsRecomputedBySpecification': bv}
    if name in faults: ent['plantedFaults'] = faults[name]
    total = ent['oldVmTestsPassed'] + ent['stateTestCasesEqualToFiller'] + ent['executionsCheckedStepByStepAgainstSpecification']
    ent['outsideTests'] = ent['oldVmTestsPassed'] + ent['stateTestCasesEqualToFiller'] + ent['stateTestCasesIdenticalToSpecification']
    (passed if total > 0 else none).append(ent)
ran = [r for r in sp['records'] if r['status'] == 'ran']
out = {
 '_about': 'Which opcodes and library routines of this review\'s own reference (tools/opdiff/pyevm.py, evm.py, v4math.py) have passed tests that this review did not write. A result that rests only on the reference is grade D for an opcode that is not listed under passed.',
 'date': '2026-11-30', 'cycle': 40, 'unit': 'theme-reference-outside-oracles',
 'reference': {'pyevm.py sha256': vm['summary']['evmSha256'], 'runtimeSha256': census['sha256'], 'runtimeBytes': census['runtimeBytes']},
 'passed': passed, 'failed': [], 'noOutsideTest': none, 'notRun': 'none of the opcodes in the PoolManager runtime; see limits',
 'differences': {'oldVmTests': {'files': vm['summary']['files'], **vm['summary']['status'], 'differencesExplained': 'gas0 and gas1 store the GAS value; mloadOutOfGasError2, return1 and sha3_3 run out of gas in the specification with the gas the test gives (out/vm-diff-check.json); sha3_bigOffset2 needs memory above the 16 MiB cap of pyevm.py with 68.7 billion gas and succeeds in the specification'},
                 'stateTestFillers': {'cases': st['summary']['cases'], **st['summary']['status'], 'firstCauseOfEachDifference': tri['summary']},
                 'stepComparisonWithSpecification': {'cases': sc['summary']['cases'], **sc['summary']['class'], 'stepsChecked': sc['summary']['stepsCheckedTotal'],
                                                     'other': 'the 8 cases classed other are a trace format difference at an undefined opcode; rerun with the two formats aligned in stepcompare-gasfeed-addendum.json: ' + json.dumps(add['summary']['class'])}},
 'specificationRun': {'package': 'ethereum/execution-specs master, ethereum.__version__ ' + sp['summary']['specVersion'], 'fork': 'cancun', 'cases': len(ran), 'stateRootEqualsFilledTest': sum(r['rootMatches'] for r in ran),
                      'stateRootDiffers': [f"{r['dir']}/{r['file']} d{r['d']}" for r in ran if not r['rootMatches']], 'notRun': sp['summary']['status']},
 'reviewBattery': {'vectors': bs['vectorsRun'], 'expectedWordsEqualToSpecification': bs['vectorsRun'] - bs['mismatches'], 'mismatches': bs['mismatches'], 'dispatcherSha256': bs['dispatcherSha256']},
 'poolManagerRuntime': (lambda j: {'what': 'pyevm.py and the execution specification step by step on the 550 scripts of pmdiff.py and pmdiff2.py', **j['summary']})(L('pm-spec-compare.json')),
 'operandCensus': {'withPyevm': L('operand-census.json'), 'withSpecification': L('operand-census-spec.json')},
 'cpuModels': {'x86-64 against this machine\'s processor': (lambda j: {**{k: v for k, v in j['summary'].items() if k != 'mnemonicsExecuted'}, 'perRoutine': {r: {k: v for k, v in a.items() if k != 'builds'} for r, a in j['perRoutine'].items()}})(L('cpu-model.json')),
               'x86-64 planted faults': L('cpu-faults.json')['summary'],
               'AArch64 against the x86-64 processor (weaker)': (lambda j: {**{k: v for k, v in j['summary'].items() if k != 'mnemonicsExecuted'}})(L('a64-model.json')),
               'instructionsTheX86ModelLacks': 'rol, ror, rorx, popcnt, pcmpgtd, rep stos, high byte registers (ah, dh), calls through the PLT; each raises in the model'},
 'harness': {'plantedFaults': fm['summary']},
 'v4math': {'authorsVectors': vv['summary']['authorsVectors'], 'freshArithmetic': vv['summary']['fresh'], 'plantedFaults': vf['summary']},
 'limits': ['pyevm.py has no gas: every test whose result depends on gas is outside this table (the differences above are all of that kind).',
            'pyevm.py halts when memory would pass 16 MiB; the specification has no such limit. Reaching it costs 538,443,776 gas for memory alone.',
            'MULMOD with modulus 2^256-1 and a product that is a nonzero multiple of it is not tested by any fetched Ethereum test file; it is covered by 4,674 vectors of the review battery whose expected words the specification recomputed.',
            'Opcodes pyevm.py does not implement (CALLCODE, CREATE, CREATE2, SELFDESTRUCT, EXTCODECOPY, ORIGIN, GASPRICE, block opcodes, EXTCODEHASH in this copy) are not in the PoolManager runtime and were not tested.'],
 'sources': ['https://raw.githubusercontent.com/ethereum/legacytests/master/Constantinople/VMTests/vmArithmeticTest/mulmod0.json', 'https://raw.githubusercontent.com/ethereum/legacytests/master/Cancun/GeneralStateTests/VMTests/vmArithmeticTest/mulmod.json',
             'https://raw.githubusercontent.com/ethereum/legacytests/master/src/LegacyTests/Cancun/GeneralStateTestsFiller/VMTests/vmArithmeticTest/mulmodFiller.yml',
             'https://raw.githubusercontent.com/ethereum/execution-specs/master/src/ethereum/forks/cancun/vm/instructions/arithmetic.py', 'research/network-risk/cycles/040/theme-reference-outside-oracles.work/MANIFEST.json']}
json.dump(out, open(os.path.join(W, 'out', 'reference-oracle.json'), 'w'), indent=1)
print('passed', len(passed), 'noOutsideTest', [e['opcode'] for e in none])
for e in passed:
    if e['opcode'] in ('MULMOD', 'ADDMOD', 'SAR', 'SIGNEXTEND', 'SDIV', 'SMOD', 'BYTE', 'TSTORE', 'TLOAD', 'JUMPI', 'MCOPY', 'KECCAK256', 'EXP', 'INVALID', 'PUSH26', 'SELFBALANCE', 'STATICCALL', 'LOG4', 'DUP16', 'SWAP16'):
        print(e['opcode'], e['oldVmTestsPassed'], e['stateTestCasesEqualToFiller'], e['executionsCheckedStepByStepAgainstSpecification'], e['stateTestCasesIdenticalToSpecification'], e['reviewBatteryVectorsRecomputedBySpecification'])
