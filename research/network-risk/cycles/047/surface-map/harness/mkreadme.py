#!/usr/bin/env python3
"""Builds results/README.md: selector table, one example per selector with expected value computed in python3
(reference model in probe.py), cross-checked against a live eth_call. python3 -I mkreadme.py --rpc http://127.0.0.1:18548"""
import sys, os, json, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__)); RES = os.path.join(HERE, '..', 'results')
rpc = sys.argv[sys.argv.index('--rpc') + 1] if '--rpc' in sys.argv else 'http://127.0.0.1:18548'
sys.argv = [sys.argv[0], '--rpc', rpc, '--n', '1']
spec = importlib.util.spec_from_file_location('selftest', os.path.join(HERE, 'selftest.py')); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
P = S.P
refs = {c[0]: c for c in S.mk_cases()}
Q = P.Q96
t = lambda x: int(P.ref_sqrt_at_tick_exact(x))
ex = {
 'mulDiv(uint256,uint256,uint256)': [Q, 3 * Q, 1 << 100],
 'mulDivRoundingUp(uint256,uint256,uint256)': [10, 10, 3],
 'getNextSqrtPriceFromAmount0RoundingUp(uint160,uint128,uint256,bool)': [Q, 10**18, 10**15, True],
 'getNextSqrtPriceFromAmount1RoundingDown(uint160,uint128,uint256,bool)': [Q, 10**18, 10**15, True],
 'getNextSqrtPriceFromInput(uint160,uint128,uint256,bool)': [Q, 10**18, 10**15, True],
 'getNextSqrtPriceFromOutput(uint160,uint128,uint256,bool)': [Q, 10**18, 10**15, False],
 'getAmount0Delta(uint160,uint160,uint128,bool)': [t(-600), t(600), 10**18, True],
 'getAmount1Delta(uint160,uint160,uint128,bool)': [t(-600), t(600), 10**18, False],
 'absDiff(uint160,uint160)': [5, 12],
 'getAmount0DeltaSigned(uint160,uint160,int128)': [t(-600), t(600), 10**18],
 'getAmount1DeltaSigned(uint160,uint160,int128)': [t(-600), t(600), -10**18],
 'computeSwapStep(uint160,uint160,uint128,int256,uint24)': [Q, t(-600), 10**18, -10**15, 3000],
 'getSqrtPriceTarget(bool,uint160,uint160)': [True, t(-60), t(-100)],
 'getSqrtPriceAtTick(int24)': [-887272],
 'getTickAtSqrtPrice(uint160)': [t(12345) + 1],
 'maxUsableTick(int24)': [60], 'minUsableTick(int24)': [60],
 'mostSignificantBit(uint256)': [1 << 200], 'leastSignificantBit(uint256)': [3 << 77],
 'compress(int24,int24)': [-61, 60], 'position(int24)': [-1],
 'addDelta(uint128,int128)': [1000, -1],
 'divRoundingUp(uint256,uint256)': [7, 2], 'simpleMulDiv(uint256,uint256,uint256)': [7, 5, 3],
 'toUint160(uint256)': [1 << 159], 'toUint128FromUint256(uint256)': [1 << 127], 'toUint128FromInt128(int128)': [5],
 'toInt128FromInt256(int256)': [-5], 'toInt256(uint256)': [5], 'toInt128FromUint256(uint256)': [(1 << 127) - 1],
 'getZeroForOneFee(uint24)': [(300 << 12) | 100], 'getOneForZeroFee(uint24)': [(300 << 12) | 100],
 'isValidProtocolFee(uint24)': [(1000 << 12) | 1000], 'calculateSwapFee(uint16,uint24)': [1000, 3000],
 'isDynamicFee(uint24)': [0x800000], 'isValidLPFee(uint24)': [1000001], 'validateLPFee(uint24)': [1000000],
 'getInitialLPFee(uint24)': [0x800000], 'isOverride(uint24)': [0x400000 | 3000], 'removeOverrideFlag(uint24)': [0x400000 | 3000],
 'removeOverrideFlagAndValidate(uint24)': [0x400000 | 3000],
 'tickSpacingToMaxLiquidityPerTick(int24)': [60],
 'toBalanceDeltaRaw(int128,int128)': [-5, 7],
 'balanceDeltaAdd(int256,int256)': [P.bd_s(P.bd(-5, 7)), P.bd_s(P.bd(2, 3))],
 'balanceDeltaSub(int256,int256)': [P.bd_s(P.bd(-5, 7)), P.bd_s(P.bd(2, 3))],
 'balanceDeltaAmount0(int256)': [P.bd_s(P.bd(-5, 7))], 'balanceDeltaAmount1(int256)': [P.bd_s(P.bd(-5, 7))],
 'toBeforeSwapDeltaRaw(int128,int128)': [-5, 7], 'beforeSwapSpecified(int256)': [P.bd_s(P.bd(-5, 7))], 'beforeSwapUnspecified(int256)': [P.bd_s(P.bd(-5, 7))],
 'slot0SqrtPriceX96(bytes32)': [(3000 << 208) | (7 << 184) | ((-60 & 0xffffff) << 160) | Q],
 'slot0Tick(bytes32)': [(3000 << 208) | (7 << 184) | ((-60 & 0xffffff) << 160) | Q],
 'slot0ProtocolFee(bytes32)': [(3000 << 208) | (7 << 184) | ((-60 & 0xffffff) << 160) | Q],
 'slot0LpFee(bytes32)': [(3000 << 208) | (7 << 184) | ((-60 & 0xffffff) << 160) | Q],
 'slot0SetSqrtPriceX96(bytes32,uint160)': [0, Q], 'slot0SetTick(bytes32,int24)': [0, -60], 'slot0SetProtocolFee(bytes32,uint24)': [0, 7], 'slot0SetLpFee(bytes32,uint24)': [0, 3000],
 'calculatePositionKey(address,int24,int24,bytes32)': [0x1111111111111111111111111111111111111111, -60, 60, 7],
 'computeDeltaSlot(address,address)': [0x1111111111111111111111111111111111111111, 0],
 'currencyToId(address)': [0x2222222222222222222222222222222222222222], 'currencyFromId(uint256)': [(1 << 200) | 0x3333],
 'hasPermission(address,uint160)': [0x00000000000000000000000000000000000000c0, 128],
 'isValidHookAddress(address,uint24)': [0x00000000000000000000000000000000000000c0, 3000],
}
abi = json.load(open(os.path.join(RES, 'SrcProbe.abi.json')))
mi = json.load(open(os.path.join(RES, 'SrcProbe.methodIdentifiers.json')))
rows = []
code = open(os.path.join(RES, 'SrcProbe.runtime.hex')).read().strip()
pr = P.Probe(rpc, P.PROBE_ADDR, code if code.startswith('0x') else '0x' + code)
def show(v):
    if isinstance(v, bytes): return '0x' + v.hex()
    return str(v)
bad = 0
for sig, sel in sorted(mi.items()):
    if sig in ex:
        if sig in refs:
            _, outs, gen, ref = refs[sig]
            kind, val = ref(*ex[sig])
        elif sig == 'getSqrtPriceAtTick(int24)':
            outs, kind, val = ['uint160'], 'ok', [P.MIN_SQRT]
        else:  # getTickAtSqrtPrice: floor(2*ln(p/2^96)/ln(1.0001)) with Decimal
            from decimal import Decimal
            pz = Decimal(ex[sig][0]) / Decimal(P.Q96)
            outs, kind, val = ['int24'], 'ok', [int((2 * pz.ln() / Decimal('1.0001').ln()).to_integral_value(rounding='ROUND_FLOOR'))]
        live = pr.batch([(sig, ex[sig], outs)])[0]
        exp = (kind, val)
        ok = (live[0] == 'ok' and kind == 'ok' and live[1] == val) or (live[0] == 'revert' and kind == 'revert')
        bad += 0 if ok else 1
        rows.append((sel, sig, ex[sig], 'revert' if kind == 'revert' else ', '.join(show(x) for x in val), 'agrees' if ok else 'DIFF ' + str(live)))
rows_manual = []
# functions without a reference lambda: manual examples
man = [
 ('flipThenNext(int24[],int24,int24,bool)', [[0, 60, 120], 60, 61, True], ['int24', 'bool', 'uint256', 'uint256'], [60, True, 0b111, 0]),
 ('flipThenNext(int24[],int24,int24,bool)', [[0, 60, 120], 60, 61, False], ['int24', 'bool', 'uint256', 'uint256'], [120, True, 0b111, 0]),
 ('parseSelector(bytes)', [bytes(range(1, 33)) + (5).to_bytes(32, 'big') + (3000).to_bytes(32, 'big')], ['bytes32'], [bytes([1, 2, 3, 4]) + b'\0' * 28]),
 ('parseFee(bytes)', [bytes(range(1, 33)) + (5).to_bytes(32, 'big') + (3000).to_bytes(32, 'big')], ['uint24'], [3000]),
 ('parseReturnDelta(bytes)', [bytes(range(1, 33)) + (5).to_bytes(32, 'big') + (3000).to_bytes(32, 'big')], ['int256'], [5]),
 ('transientSlots()', [], ['bytes32'] * 4, [x.to_bytes(32, 'big') for x in (0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23, 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b, 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95, 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9)]),
]
for sig, a, o, e in man:
    live = pr.batch([(sig, a, o)])[0]
    ok = live[0] == 'ok' and live[1] == e
    bad += 0 if ok else 1
    rows.append((mi[sig], sig + ('  [lte=%s]' % a[3] if sig.startswith('flip') else ''), a, ', '.join(show(x) for x in e), 'agrees' if ok else 'DIFF ' + str(live)))
for sig in ('flipTick(int24,int24)', 'nextInitializedTickWithinOneWord(int24,int24,bool)', 'bitmapWord(int16)'):
    rows.append((mi[sig], sig, '(storage-backed; stateless eth_call sees an empty bitmap: use flipThenNext)', 'next=(compressed-bitPos)*spacing, initialized=false on empty bitmap; bitmapWord=0', 'not exercised statelessly'))
covered = {r[1].split('  ')[0] for r in rows}
missing = [s for s in mi if s not in covered]
md = ['# SrcProbe: selectors, examples, expected values', '',
 'Probe runtime: `results/SrcProbe.runtime.hex` (%d bytes). ABI: `results/SrcProbe.abi.json`. Source: `harness/SrcProbe.sol` (imports `src/libraries/*`, `src/types/*` unchanged).' % ((len(code) - 2) // 2 if code.startswith('0x') else len(code) // 2),
 'Build: default profile (solc 0.8.26, via_ir, optimizer_runs 44444444, cancun), `forge build` in `tree/` with the probe copied to `tree/test/SrcProbe.sol`.', '',
 '## How to use against any network (read-only)', '',
 'The probe has no constructor and no immutables. Place the runtime at any scratch address with a state override on `eth_call`:', '',
 '```',
 'curl -s -X POST -H "content-type: application/json" --data @results/curl/probe_mulDiv.json $RPC',
 '```', '',
 'Body shape (`results/curl/probe_mulDiv.json` is exactly this with the full hex in `code`):', '',
 '```json',
 '{"jsonrpc":"2.0","id":1,"method":"eth_call","params":[{"to":"%s","data":"0xaa9a0912<a><b><d>"},"latest",{"%s":{"code":"0x<SrcProbe.runtime.hex>"}}]}' % (P.PROBE_ADDR, P.PROBE_ADDR),
 '```', '',
 'Generate other bodies with `python3 -I harness/probe.py`-based helpers: `Probe(rpc, addr, code).body(sig, args)` (see `harness/mkbody.py`). Batches of more than about 30 calls with the 27 KB override exceed anvil default 2 MB body limit; other nodes may differ.', '',
 'Expected return of the body in `results/curl/probe_mulDiv.json` (mulDiv(2^96, 3*2^96, 2^100)): `0x%064x`.' % (3 << 92),
 'Return values are ABI words; a revert returns the 4-byte custom error selector (e.g. `0x0d89438e` DelegateCallNotAllowed, `0x93dafdf1` SafeCastOverflow, `0x8b86327a` InvalidTick(int24), `0x61487524` InvalidSqrtPrice(uint160), `0xd4d8f3e6` TickMisaligned) or empty data for bare `require`.', '',
 '## Selector table (one example each; expected computed in python3 from `harness/probe.py` reference model)', '',
 '| selector | signature | example args | expected | live anvil eth_call |', '|---|---|---|---|---|']
for sel, sig, a, e, st in rows:
    md.append('| 0x%s | `%s` | `%s` | `%s` | %s |' % (sel, sig, str(a).replace('|', '/'), e.replace('|', '/'), st))
md += ['', 'Missing rows: %s' % (missing or 'none'), 'Rows with DIFF: %d' % bad, '',
 '## Observed implementation facts (EVM semantics visible through the probe)', '',
 '* `getNextSqrtPriceFromAmount1RoundingDown(sqrtP, 0, amount<=2^160-1, add=false)` returns `sqrtP` unchanged instead of reverting (UnsafeMath.divRoundingUp divides by zero in assembly, EVM returns 0). Callers guard liquidity != 0 in `getNextSqrtPriceFromInput/Output`; see sensitivity.json site S-SPM-07.',
 '* `TickBitmap.compress(tick, 0)` returns 0 (sdiv/smod by zero in EVM give 0); PoolManager.initialize bounds tickSpacing to [1, 32767].',
 '',
 '## PoolManager (this checkout) at a scratch address', '',
 '* File: `results/PoolManager.runtime.0x5FbDB2315678afecb367f032d93F642f64180aa3.hex` (24009 bytes, 1 immutable: the 20-byte `address(this)` embedded by NoDelegateCall at byte offset 13618..13637 of the runtime, right after a PUSH20 at 13617).',
 '* Produced by: fresh `anvil --hardfork cancun`, `cast send --unlocked --from 0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266 --create <creationBytecode ++ abi.encode(owner)>` (deployer nonce 0), owner = `0x00000000000000000000000000000000000c0de0`, then `cast code`.',
 '* `owner` is storage slot 0 (low 160 bits), see `results/PoolManager.storageLayout.json`; slot 1 protocolFeesAccrued, 2 protocolFeeController, 3 isOperator, 4 balanceOf, 5 allowance, 6 _pools.',
 '* Override body at the scratch address (owner set through `stateDiff` slot 0): `results/curl/poolmanager_initialize_at_scratch.json` returns tick `0x00..00` (success). The same code at another address (`results/curl/poolmanager_initialize_at_other_address.json`) reverts `0x0d89438e` (DelegateCallNotAllowed), which proves the immutable must match the address used in the override.',
 '* Runtime in `results/ir/PoolManager.deployedBytecode.hex` differs from the deployed runtime only in the 20 immutable bytes (zeros at compile time).', '']
open(os.path.join(RES, 'README.md'), 'w').write('\n'.join(md))
print('rows', len(rows), 'diff', bad, 'missing', missing)
