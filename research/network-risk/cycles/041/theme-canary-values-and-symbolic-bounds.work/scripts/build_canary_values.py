"""Assemble CANARY-values.json from the four agreeing routes (A, B, C, D). Every expected value is taken from route D (forge)
and asserted equal on A, B and every route C endpoint before it is written."""
import json
A = json.load(open('out/routeA.json')); B = json.load(open('out/routeB.json')); D = json.load(open('out/routeD.json'))
C = json.load(open('raw/routeC-run1.json')); LOGS = json.load(open('raw/routeC-logs.json')); MR = json.load(open('raw/routeC-mustrevert.json'))
Z = json.load(open('out/z3-bounds.json'))
eps = [e for e in C['endpoints'] if 'seq' in e]
for s in ('current', 'tight', 'tight128'):
    for k, v in A[s].items():
        assert B[s][k] == v and D[s][k] == v, (s, k)
        for e in eps: assert e['seq'][s]['values'][k] == v, (s, k, e['url'])
logdata = {}
for r in LOGS:
    for s, ls in r.get('seq', {}).items():
        if ls: logdata[s] = {'s3': ls[0]['data'], 's5': ls[1]['data'], 'tracedBy': r['url'], 'block': r['block']}
for s in logdata:
    assert logdata[s] and D[s]['s3.log.data.keccak'] and D[s]['s5.log.data.keccak']
MINP, MAXP = 4295128739, 1461446703485210103287273052203988822378723970342
P0 = 249814948681787730560168832654246943025507189998
L = 111784961187105461123044393390


def swapfields(v, t):
    return {f: v[f'{t}.log.{f}'] for f in ('amount0', 'amount1', 'sqrtPriceX96', 'liquidity', 'tick', 'fee')}


def seq(name, fee, amt, tight):
    v = D[name]
    st = []
    st.append({'step': 1, 'call': 'initialize', 'target': 'PoolManager', 'args': {'key': {'currency0': '0x0000000000000000000000000000000000000000', 'currency1': '<test token, any address above zero>', 'fee': fee, 'tickSpacing': 32767, 'hooks': '0x0000000000000000000000000000000000000000'}, 'sqrtPriceX96': str(P0)}, 'value': '0',
               'expect': {'Initialize.tick': v['s1.initialize.tick'], 'Initialize.sqrtPriceX96': str(P0)}})
    st.append({'step': 2, 'call': 'unlock -> modifyLiquidity', 'args': {'tickLower': 851942, 'tickUpper': 884709, 'liquidityDelta': str(L), 'salt': '0x00'}, 'value': '28561920818 wei sent with settle()',
               'expect': {'callerDelta.amount0': v['s2.callerDelta.amount0'], 'callerDelta.amount1': v['s2.callerDelta.amount1'], 'liquidity (pool)': v['s2.liquidity'], 'feeGrowthGlobal0X128': v['s2.feeGrowthGlobal0X128'], 'feeGrowthGlobal1X128': v['s2.feeGrowthGlobal1X128']}})
    st.append({'step': 3, 'call': 'unlock -> swap', 'args': {'zeroForOne': False, 'amountSpecified': str(amt), 'sqrtPriceLimitX96': str(MAXP - 1)}, 'value': '0',
               'settle': 'sync(token), transfer, settle() in parts of at most 2^127-1 (PoolManager.sol:364); take the native output',
               'expect': {'Swap': swapfields(v, 's3'), 'Swap.dataKeccak': v['s3.log.data.keccak'], 'callerDelta': [v['s3.callerDelta.amount0'], v['s3.callerDelta.amount1']],
                          'feeGrowthGlobal0X128': v['s3.feeGrowthGlobal0X128'], 'feeGrowthGlobal1X128': v['s3.feeGrowthGlobal1X128']}})
    st.append({'step': 4, 'call': 'unlock -> donate', 'args': {'amount0': '1', 'amount1': '1'}, 'value': '1 wei with settle()',
               'expect': {'callerDelta': [v['s4.callerDelta.amount0'], v['s4.callerDelta.amount1']], 'feeGrowthGlobal0X128': v['s4.feeGrowthGlobal0X128'], 'feeGrowthGlobal1X128': v['s4.feeGrowthGlobal1X128']}})
    n = 5
    if tight:
        st.append({'step': n, 'call': 'unlock -> donate', 'args': {'amount0': '0', 'amount1': str(1 << 97)}, 'value': '0',
                   'expect': {'callerDelta': [v['s4b.callerDelta.amount0'], v['s4b.callerDelta.amount1']], 'feeGrowthGlobal0X128': v['s4b.feeGrowthGlobal0X128'], 'feeGrowthGlobal1X128': v['s4b.feeGrowthGlobal1X128']}}); n += 1
    st.append({'step': n, 'call': 'unlock -> swap', 'args': {'zeroForOne': True, 'amountSpecified': '1000', 'sqrtPriceLimitX96': str(MINP + 1)}, 'value': f"{-int(v['s5.callerDelta.amount0'])} wei with settle()",
               'expect': {'Swap': swapfields(v, 's5'), 'Swap.dataKeccak': v['s5.log.data.keccak'], 'callerDelta': [v['s5.callerDelta.amount0'], v['s5.callerDelta.amount1']],
                          'feeGrowthGlobal0X128': v['s5.feeGrowthGlobal0X128'], 'feeGrowthGlobal1X128': v['s5.feeGrowthGlobal1X128']}}); n += 1
    if not tight:
        st.append({'step': n, 'call': 'unlock -> donate (Monad step)', 'args': {'amount0': '0', 'amount1': str(1 << 97)}, 'value': '0',
                   'expect': {'callerDelta': [v['s6.callerDelta.amount0'], v['s6.callerDelta.amount1']], 'feeGrowthGlobal0X128': v['s6.feeGrowthGlobal0X128'], 'feeGrowthGlobal1X128': v['s6.feeGrowthGlobal1X128']}})
    return {'poolIdWithForgeTokenAddress': v['poolId'], 'note': 'poolId depends on the token address; the storage words sit at keccak256(abi.encode(poolId, 6)) + 1 and + 2 (src/libraries/StateLibrary.sol:11-14, :157-170)',
            'netCost': {'nativeWei': v['native.spentByRunner'], 'tokenUnits': v['token.netSpentByRunner']}, 'steps': st,
            'swapLogDataFromTrace': logdata.get(name)}


out = {
    'unit': 'theme-canary-values-and-symbolic-bounds', 'cycle': 41, 'written': '2026-12-01',
    'agreement': 'Every value below is byte equal on four routes that share no code: A fresh Python integer formulas (scripts/routeA.py), B the cycle 40 verifier Go model with a new main (build/gomodel), C the deployed PoolManager runtime by eth_call on 11 endpoints of 7 networks (raw/routeC-run1.json), D src/ compiled by solc 0.8.26 and run in revm by forge with real settlement (forge/test/Canary.t.sol). Swap log data of steps 3 and the exact-output step were also read from a debug_traceCall on rpc.monad.xyz and their keccak equals forge\'s.',
    'sequences': {
        'current': seq('current', 3000, -2000, False),
        'tight': seq('tight', 0, -((1 << 127) - 1), True),
        'tight128_recommended': seq('tight128', 0, -(1 << 127), True)},
    'mustRevert': {'what': 'After steps 1-2 of either sequence, swap zeroForOne false with amountSpecified +(2^127-1) (exact output of currency0) and sqrtPriceLimitX96 MAX_SQRT_PRICE-1. It must revert with SafeCastOverflow (0x93dafdf1). Send it with a gas limit that covers a full run (about 300,000) and check the receipt status is 0 and the revert data is 0x93dafdf1.',
                   'checks': 'The amount in of the step toward tick 884709 is the wide getAmount1Delta word at SwapMath.sol:102 (about 2^160); Pool.sol:455 must reject it. A producer that returns a word below 2^127 there would let the swap succeed and pay out up to the pool\'s currency0 for that word.',
                   'evidence': '[D] eth_call: every endpoint answered the revert with 0x93dafdf1 for fee 3000 and fee 0 (raw/routeC-mustrevert.json); route A reverts with SafeCastOverflow (out/routeA-sweep.json).'},
    'reach': {
        'step3_current (exact input 2000, fee 3000)': 'The wide word at SwapMath.sol:68 is used only in the comparison at :69. Detects a wrong word w <= 1994 (the step then reaches tick 884709 and the log shows another price, liquidity 0, and the next donate reverts). Cannot see any w >= 1995.',
        'step3_tight (exact input 2^127-1, fee 0)': 'Detects every w <= 2^127-1 (z3 unsat for a log-preserving w <= 2^127-1; halmos: the step outputs equal the true ones exactly when w > 2^127-1). Cannot see w >= 2^127. The single word in that band that can change a successful swap anywhere is w = 2^127 (a swap of exactly -2^127 at fee 0); every w >= 2^127+1 makes any swap that would use it revert at Pool.sol:455-459, because the true wide word is at least 2^160 and an exact input swap can consume at most 2^127.',
        'step3_tight128 (exact input 2^127, fee 0)': 'Detects every w <= 2^127, so every wrong word at this call site that can change the result of any successful exact-input swap. Words above 2^127 are invisible and change no successful swap at this call site.',
        'zero-liquidity step before the range (SwapMath.sol:68 with liquidity 0)': 'In the tight sequences a wrong word w1 != 0 there always changes the log (z3 unsat), because 2^96/L is 0.709 and the fractional part of (2^127-1)*2^96/L is 0.045, so one unit less input lowers the price.',
        'exact-output step (amount 1000)': 'The word at SwapMath.sol:89 (amount out to tick 851942, true value 1993 in current and in tight) is used only at :91. Detects w <= 1000 (step reaches the tick, liquidity becomes 0, log changes); cannot see w >= 1001. A wrong amount-in word at :101 always changes log amount0 (z3 unsat) unless it reverts. The word at :89 is narrow here; the wide form of :89 is not exercised by any step.',
        'donate (1,1) and (0,2^97)': 'Every wrong quotient changes the fee growth word read back (z3 unsat: x -> before + x mod 2^256 is a bijection). Read the storage word; the Donate log carries only the amounts. donate(1,1) and the swap fee growth do not detect a Q128 off by one in the quotient; donate(0,2^97) does (planted fault in route A).',
        'not covered': 'getAmount1Delta at SwapMath.sol:85 with a wide product (exact input zeroForOne): reaching a price where it is wide needs at least 2^160 units of currency1 paid in, so no canary can run it on a sound chain. MULMOD or DIV faults that are not word level at these sites (for example a fault that fires only on operands no step uses) are outside every statement here.'},
    'perNetwork': {
        'MegaETH (4326)': 'Send current, tight128 and the must-revert step. The block producer has never run the wide branch or donate; afterwards run the public stateless validator on the blocks.',
        'HyperEVM (999)': 'Send current, tight128 and the must-revert step. The producer has never run the wide branch, donate or an exact-output step. Check both replica builds import the blocks and serve equal logs.',
        'Tempo (4217)': 'Send current and tight128 after T14 is live (per CANARY.md 8 December 2026 15:00 UTC, not rechecked here); donate has never been mined there.',
        'Monad (143)': 'Send current (with the donate(0,2^97) step), tight128 and the must-revert step. Validators run native code that eth_call does not run.',
        'Arc (5042), Elysium (99901)': 'Send current and tight128; neither serves traces, so nothing else classifies these paths.',
        'Other 15 networks': 'Optional. Several client implementations or a fault proof re-execute each block there (see networks.json); the canary adds a mined record of the tight word band and of donate(0,2^97), which no read-only call can give, but no network property calls for it. Zora has no Donate log in its history (CANARY.md); a donate(1,1) there is cheap.'},
    'transientCheck': {'call1': 'sync(token) alone, in its own transaction', 'call2': 'in a later transaction of the same block, a contract reads exttload(0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9) and exttload(0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95) and stores both',
                       'expect': 'both words zero', 'ifNonzero': 'A surviving sync makes the next caller\'s native settle() revert NonzeroNativeValue (PoolManager.sol:353-356) until someone calls sync(address(0)), and lets the next caller book through settle() every token balance rise since the stale sync that came in without its own sync (PoolManager.sol:357-364); forge test: 777 units credited to a caller that paid nothing.'},
    'costCorrection': 'CANARY.md says the current sequence costs 28,561,920,818 wei and 2,001 token units. With donate(1,1) and the exact-output swap settled, the net cost measured in forge is 28,561,920,821 wei and 1,001 token units (2,001 paid, 1,000 received), plus 2^97 units for the Monad step.'
}
json.dump(out, open('CANARY-values.json', 'w'), indent=1)
print('ok', {k: len(v['steps']) for k, v in out['sequences'].items()})
