"""tools/opdiff/v4math.py against (A) the expected values the project's authors wrote in test/libraries and
(B) integer arithmetic written fresh for this unit from the formulas (exact rationals, no opcode emulation).

(A) Every vector names the test function it was read from. Before a vector is used the script opens the test
    file and checks that the function exists and that each literal of the vector occurs in its body, so a
    transcription slip in this file shows up as an error instead of as a pass.
(B) The fresh side never calls evm.py or v4math.py. It uses Python integers: floor and ceiling division, and
    for the tick prices a 90 digit decimal evaluation of sqrt(1.0001^tick) * 2^96."""
import sys, os, re, json, random, decimal
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); ROOT = os.path.join(W, '..', '..', '..', '..', '..')
sys.path.insert(0, os.path.join(W, '..', '..', '..', 'tools', 'opdiff'))
import v4math as V

M256 = (1 << 256) - 1; U160 = (1 << 160) - 1; U128 = (1 << 128) - 1; Q96 = 1 << 96; Q128 = 1 << 128; E = 10 ** 18
P11 = 79228162514264337593543950336; P21 = 112045541949572279837463876454; P121 = 87150978765690771352898345369
P101 = 79623317895830914510639640423; P1000 = 250541448375047931186413801569; P10000 = 792281625142643375935439503360; P14 = 39614081257132168796771975168
MIN_TICK, MAX_TICK = -887272, 887272; MINP = 4295128739; MAXP = 1461446703485210103287273052203988822378723970342
BIGP = 20282409603651670423947251286016
REV = 'revert'


def call(fn, *a):
    try: return fn(*a)
    except V.Revert: return REV


# ---------------- (A) authors' vectors: (file, test function, literals that must occur in its body, thunk, expected)
A = []
def vec(file, fn, lits, thunk, exp): A.append((file, fn, [str(x) for x in lits], thunk, exp))

T = 'test/libraries/TickMath.t.sol'
vec(T, 'test_getSqrtPriceAtTick_isValidMinTick', [4295128739], lambda: V.get_sqrt_price_at_tick(MIN_TICK), 4295128739)
vec(T, 'test_getSqrtPriceAtTick_isValidMinTickAddOne', [4295343490], lambda: V.get_sqrt_price_at_tick(MIN_TICK + 1), 4295343490)
vec(T, 'test_getSqrtPriceAtTick_isValidMaxTick', [MAXP], lambda: V.get_sqrt_price_at_tick(MAX_TICK), MAXP)
vec(T, 'test_getSqrtPriceAtTick_isValidMaxTickSubOne', [1461373636630004318706518188784493106690254656249], lambda: V.get_sqrt_price_at_tick(MAX_TICK - 1), 1461373636630004318706518188784493106690254656249)
vec(T, 'test_getSqrtPriceAtTick_throwsForInt24Min', ['type(int24).min'], lambda: call(V.get_sqrt_price_at_tick, -(1 << 23)), REV)
vec(T, 'test_getSqrtPriceAtTick_throwsForTooLow', ['MIN_TICK - 1'], lambda: call(V.get_sqrt_price_at_tick, MIN_TICK - 1), REV)
vec(T, 'test_getSqrtPriceAtTick_throwsForTooHigh', ['MAX_TICK + 1'], lambda: call(V.get_sqrt_price_at_tick, MAX_TICK + 1), REV)
vec(T, 'test_getSqrtPriceAtTick_isLessThanJSImplMinTick', [6085630636], lambda: V.get_sqrt_price_at_tick(MIN_TICK) < 6085630636, True)
vec(T, 'test_getSqrtPriceAtTick_isGreaterThanJSImplMaxTick', [1033437718471923706666374484006904511252097097914], lambda: V.get_sqrt_price_at_tick(MAX_TICK) > 1033437718471923706666374484006904511252097097914, True)
vec(T, 'test_getTickAtSqrtPrice_throwsForTooLow', ['MIN_SQRT_PRICE - 1'], lambda: call(V.get_tick_at_sqrt_price, MINP - 1), REV)
vec(T, 'test_getTickAtSqrtPrice_throwsForTooHigh', ['MAX_SQRT_PRICE'], lambda: call(V.get_tick_at_sqrt_price, MAXP), REV)
vec(T, 'test_getTickAtSqrtPrice_isValidMinSqrtPrice', ['MIN_TICK'], lambda: V.get_tick_at_sqrt_price(MINP), MIN_TICK)
vec(T, 'test_getTickAtSqrtPrice_isValidMinSqrtPricePlusOne', [4295343490], lambda: V.get_tick_at_sqrt_price(4295343490), MIN_TICK + 1)
vec(T, 'test_getTickAtSqrtPrice_isValidPriceClosestToMaxTick', ['MAX_SQRT_PRICE - 1', 'MAX_TICK - 1'], lambda: V.get_tick_at_sqrt_price(MAXP - 1), MAX_TICK - 1)
vec(T, 'test_getTickAtSqrtPrice_isValidMaxSqrtPriceMinusOne', [1461373636630004318706518188784493106690254656249], lambda: V.get_tick_at_sqrt_price(1461373636630004318706518188784493106690254656249), MAX_TICK - 1)

S = 'test/libraries/SqrtPriceMath.t.sol'
fi, fo = V.next_price_from_input, V.next_price_from_output
vec(S, 'test_getNextSqrtPriceFromInput_revertsIfPriceIsZero', ['0, 1, 0.1 ether, false'], lambda: call(fi, 0, 1, E // 10, False), REV)
vec(S, 'test_getNextSqrtPriceFromInput_revertsIfLiquidityIsZero', ['1, 0, 0.1 ether, true'], lambda: call(fi, 1, 0, E // 10, True), REV)
vec(S, 'test_getNextSqrtPriceFromInput_revertsIfInputAmountOverflowsThePrice', ['MAX_UINT160 - 1', 1024], lambda: call(fi, U160 - 1, 1024, 1024, False), REV)
vec(S, 'test_getNextSqrtPriceFromInput_anyInputAmountCannotUnderflowThePrice', ['2 ** 255'], lambda: fi(1, 1, 1 << 255, True), 1)
vec(S, 'test_getNextSqrtPriceFromInput_returnsInputPriceIfAmountInIsZeroAndZeroForOneEqualsTrue', ['SQRT_PRICE_1_1'], lambda: fi(P11, 1, 0, True), P11)
vec(S, 'test_getNextSqrtPriceFromInput_returnsInputPriceIfAmountInIsZeroAndZeroForOneEqualsFalse', ['SQRT_PRICE_1_1'], lambda: fi(P11, 1, 0, False), P11)
vec(S, 'test_getNextSqrtPriceFromInput_returnsTheMinimumPriceForMaxInputs', ['Constants.MAX_UINT256 - Constants.MAX_UINT128 << 96 / sqrtP'], lambda: fi(U160 - 1, U128, (M256 - U128) << (96 // (U160 - 1)), True), 1)
vec(S, 'test_getNextSqrtPriceFromInput_inputAmountOf0_1Currency1', ['SQRT_PRICE_121_100'], lambda: fi(P11, E, E // 10, False), P121)
vec(S, 'test_getNextSqrtPriceFromInput_inputAmountOf0_1Currency0', [72025602285694852357767227579], lambda: fi(P11, E, E // 10, True), 72025602285694852357767227579)
vec(S, 'test_getNextSqrtPriceFromInput_amountInGreaterThanType_uint96_maxAndZeroForOneEqualsTrue', [624999999995069620, '2 ** 100'], lambda: fi(P11, 10 * E, 1 << 100, True), 624999999995069620)
vec(S, 'test_getNextSqrtPriceFromInput_canReturn1WithEnoughAmountInAndZeroForOneEqualsTrue', ['MAX_UINT256 / 2'], lambda: fi(P11, 1, M256 // 2, True), 1)
vec(S, 'test_getNextSqrtPriceFromOutput_revertsIfPriceIsZero', ['0, 1, 0.1 ether, false'], lambda: call(fo, 0, 1, E // 10, False), REV)
vec(S, 'test_getNextSqrtPriceFromOutput_revertsIfLiquidityIsZero', ['1, 0, 0.1 ether, true'], lambda: call(fo, 1, 0, E // 10, True), REV)
vec(S, 'test_getNextSqrtPriceFromOutput_revertsIfOutputAmountIsExactlyTheVirtualReservesOfCurrency0', [BIGP, 'amountOut = 4'], lambda: call(fo, BIGP, 1024, 4, False), REV)
vec(S, 'test_getNextSqrtPriceFromOutput_revertsIfOutputAmountIsGreaterThanTheVirtualReservesOfCurrency0', [BIGP, 'amountOut = 5'], lambda: call(fo, BIGP, 1024, 5, False), REV)
vec(S, 'test_getNextSqrtPriceFromOutput_revertsIfOutputAmountIsGreaterThanTheVirtualReservesOfCurrency1', [BIGP, 262145], lambda: call(fo, BIGP, 1024, 262145, True), REV)
vec(S, 'test_getNextSqrtPriceFromOutput_revertsIfOutputAmountIsExactlyTheVirtualReservesOfCurrency1', [BIGP, 262144], lambda: call(fo, BIGP, 1024, 262144, True), REV)
vec(S, 'test_getNextSqrtPriceFromOutput_succeedsIfOutputAmountIsJustLessThanTheVirtualReservesOfCurrency1', [262143, 77371252455336267181195264], lambda: fo(BIGP, 1024, 262143, True), 77371252455336267181195264)
vec(S, 'test_getNextSqrtPriceFromOutput_puzzlingEchidnaTest', [BIGP, 'amountOut = 4'], lambda: call(fo, BIGP, 1024, 4, False), REV)
vec(S, 'test_getNextSqrtPriceFromOutput_returnsInputPriceIfAmountInIsZeroAndZeroForOneEqualsTrue', ['0.1 ether), 0, true'], lambda: fo(P11, E // 10, 0, True), P11)
vec(S, 'test_getNextSqrtPriceFromOutput_returnsInputPriceIfAmountInIsZeroAndZeroForOneEqualsFalse', ['0.1 ether), 0, false'], lambda: fo(P11, E // 10, 0, False), P11)
vec(S, 'test_getNextSqrtPriceFromOutput_outputAmountOf0_1Currency1', [88031291682515930659493278152], lambda: fo(P11, E, E // 10, False), 88031291682515930659493278152)
vec(S, 'test_getNextSqrtPriceFromOutput_outputAmountOf0_1Currency0', [71305346262837903834189555302], lambda: fo(P11, E, E // 10, True), 71305346262837903834189555302)
vec(S, 'test_getNextSqrtPriceFromOutput_revertsIfAmountOutIsImpossibleInZeroForOneDirection', ['1, Constants.MAX_UINT256, true'], lambda: call(fo, P11, 1, M256, True), REV)
vec(S, 'test_getNextSqrtPriceFromOutput_revertsIfAmountOutIsImpossibleInOneForZeroDirection', ['1, Constants.MAX_UINT256, false'], lambda: call(fo, P11, 1, M256, False), REV)
vec(S, 'test_getAmount0Delta_returns0IfLiquidityIs0', ['SQRT_PRICE_2_1, 0, true'], lambda: V.amount0_delta(P11, P21, 0, True), 0)
vec(S, 'test_getAmount0Delta_returns0IfPricesAreEqual', ['SQRT_PRICE_1_1, 0, true'], lambda: V.amount0_delta(P11, P11, 0, True), 0)
vec(S, 'test_getAmount0Delta_revertsIfPriceIsZero', ['0, 1, 1, true'], lambda: call(V.amount0_delta, 0, 1, 1, True), REV)
vec(S, 'test_getAmount0Delta_1Amount1ForPriceOf1To1_21', [90909090909090910, 'amount0 - 1'], lambda: (V.amount0_delta(P11, P121, E, True), V.amount0_delta(P11, P121, E, False)), (90909090909090910, 90909090909090909))
vec(S, 'test_getAmount0Delta_worksForPricesThatOverflow', [2787593149816327892691964784081045188247552, 22300745198530623141535718272648361505980416, 'amount0Down + 1'],
    lambda: V.amount0_delta(2787593149816327892691964784081045188247552, 22300745198530623141535718272648361505980416, E, True) - V.amount0_delta(2787593149816327892691964784081045188247552, 22300745198530623141535718272648361505980416, E, False), 1)
vec(S, 'test_getAmount1Delta_returns0IfLiquidityIs0', ['SQRT_PRICE_2_1, 0, true'], lambda: V.amount1_delta(P11, P21, 0, True), 0)
vec(S, 'test_getAmount1Delta_returns0IfPricesAreEqual', ['SQRT_PRICE_1_1, 0, true'], lambda: V.amount1_delta(P11, P11, 0, True), 0)
vec(S, 'test_getAmount1Delta_1Amount1ForPriceOf1To1_21', [100000000000000000, 'amount1 - 1'], lambda: (V.amount1_delta(P11, P121, E, True), V.amount1_delta(P11, P121, E, False)), (10 ** 17, 10 ** 17 - 1))
_sp, _l = 1025574284609383690408304870162715216695788925244, 50015962439936049619261659728067971248
vec(S, 'test_swapComputation_sqrtPTimessqrtQOverflows', [_sp, _l, 1025574284609383582644711336373707553698163132913, 'amountIn = 406', 'amount0Delta, 406'],
    lambda: (fi(_sp, _l, 406, True), V.amount0_delta(fi(_sp, _l, 406, True), _sp, _l, True)), (1025574284609383582644711336373707553698163132913, 406))

SW = 'test/libraries/SwapMath.t.sol'; cs = V.compute_swap_step
vec(SW, 'test_computeSwapStep_exactAmountIn_oneForZero_thatGetsCappedAtPriceTargetIn', [9975124224178055, 9925619580021728, 5988667735148, 'SQRT_PRICE_101_100', 'lpFee = 600', '2 ether'],
    lambda: cs(P11, P101, 2 * E, -E, 600), (P101, 9975124224178055, 9925619580021728, 5988667735148))
vec(SW, 'test_computeSwapStep_exactAmountOut_oneForZero_thatGetsCappedAtPriceTargetIn', [9975124224178055, 9925619580021728, 5988667735148, 'SQRT_PRICE_101_100'],
    lambda: cs(P11, P101, 2 * E, E, 600), (P101, 9975124224178055, 9925619580021728, 5988667735148))
vec(SW, 'test_computeSwapStep_exactAmountIn_oneForZero_thatIsFullySpentIn', [999400000000000000, 666399946655997866, 600000000000000, 'SQRT_PRICE_1000_100'],
    lambda: cs(P11, P1000, 2 * E, -E, 600), (fi(P11, 2 * E, E - 600000000000000, False), 999400000000000000, 666399946655997866, 600000000000000))
vec(SW, 'test_computeSwapStep_exactAmountOut_oneForZero_thatIsFullyReceivedIn', [2000000000000000000, 1200720432259356, 'SQRT_PRICE_10000_100'],
    lambda: cs(P11, P10000, 2 * E, E, 600), (fo(P11, 2 * E, E, False), 2000000000000000000, E, 1200720432259356))
vec(SW, 'test_computeSwapStep_amountOut_isCappedAtTheDesiredAmountOut', [417332158212080721273783715441582, 1452870262520218020823638996, 159344665391607089467575320103, 417332158212080721273783715441581],
    lambda: cs(417332158212080721273783715441582, 1452870262520218020823638996, 159344665391607089467575320103, 1, 1), (417332158212080721273783715441581, 1, 1, 1))
vec(SW, 'test_computeSwapStep_targetPriceOf1UsesPartialInputAmount', ['2, 1, 1, -3915081100057732413702495386755767, 1', 39614120871253040049813, 'SQRT_PRICE_1_4'],
    lambda: cs(2, 1, 1, -3915081100057732413702495386755767, 1), (1, P14, 0, 39614120871253040049813))
vec(SW, 'test_computeSwapStep_notEntireInputAmountTakenAsFee', ['2413, 79887613182836312, 1985041575832132834610021537970, -10, 1872'],
    lambda: cs(2413, 79887613182836312, 1985041575832132834610021537970, -10, 1872), (2413, 9, 0, 1))
vec(SW, 'test_computeSwapStep_zeroForOne_handlesIntermediateInsufficientLiquidityInExactOutputCase', [BIGP, '(sqrtP * 11) / 10', 26215, 'feeAmount, 79', 'amountRemaining = 4', 3000],
    lambda: cs(BIGP, BIGP * 11 // 10, 1024, 4, 3000), (BIGP * 11 // 10, 26215, 0, 79))
vec(SW, 'test_computeSwapStep_oneForZero_handlesIntermediateInsufficientLiquidityInExactOutputCase', [BIGP, '(sqrtP * 9) / 10', 26214, 263000, 3000],
    lambda: cs(BIGP, BIGP * 9 // 10, 1024, 263000, 3000), (BIGP * 9 // 10, 1, 26214, 1))

F = 'test/libraries/FullMath.t.sol'; md, mdu = V.mul_div, V.mul_div_rounding_up
vec(F, 'test_mulDiv_revertsWithOverflowingNumeratorAndZeroDenominator', ['Q128.mulDiv(Q128, 0)'], lambda: call(md, Q128, Q128, 0), REV)
vec(F, 'test_mulDiv_revertsIfOutputOverflows', ['Q128.mulDiv(Q128, 1)'], lambda: call(md, Q128, Q128, 1), REV)
vec(F, 'test_mulDiv_revertsOverflowWithAllMaxInputs', ['MAX_UINT256.mulDiv(MAX_UINT256, MAX_UINT256 - 1)'], lambda: call(md, M256, M256, M256 - 1), REV)
vec(F, 'test_mulDiv_validAllMaxInputs', ['MAX_UINT256.mulDiv(MAX_UINT256, MAX_UINT256), MAX_UINT256'], lambda: md(M256, M256, M256), M256)
vec(F, 'test_mulDiv_validWithoutPhantomOverflow', ['Q128 / 3', '50 * Q128 / 100, 150 * Q128 / 100'], lambda: md(Q128, 50 * Q128 // 100, 150 * Q128 // 100), Q128 // 3)
vec(F, 'test_mulDiv_validWithPhantomOverflow', ['4375 * Q128 / 1000', '35 * Q128, 8 * Q128'], lambda: md(Q128, 35 * Q128, 8 * Q128), 4375 * Q128 // 1000)
vec(F, 'test_mulDiv_phantomOverflowRepeatingDecimal', ['1 * Q128 / 3', '1000 * Q128, 3000 * Q128'], lambda: md(Q128, 1000 * Q128, 3000 * Q128), Q128 // 3)
vec(F, 'test_mulDivRoundingUp_validWithAllMaxInputs', ['MAX_UINT256.mulDivRoundingUp(MAX_UINT256, MAX_UINT256), MAX_UINT256'], lambda: mdu(M256, M256, M256), M256)
vec(F, 'test_mulDivRoundingUp_validWithNoPhantomOverflow', ['Q128 / 3 + 1'], lambda: mdu(Q128, 50 * Q128 // 100, 150 * Q128 // 100), Q128 // 3 + 1)
vec(F, 'test_mulDivRoundingUp_validWithPhantomOverflowRepeatingDecimal', ['1 * Q128 / 3 + 1'], lambda: mdu(Q128, 1000 * Q128, 3000 * Q128), Q128 // 3 + 1)
vec(F, 'test_mulDivRoundingUp_revertsIfMulDivOverflows256BitsAfterRoundingUp', [535006138814359, 432862656469423142931042426214547535783388063929571229938474969], lambda: call(mdu, 535006138814359, 432862656469423142931042426214547535783388063929571229938474969, 2), REV)
_a = 115792089237316195423570985008687907853269984659341747863450311749907997002549
vec(F, 'test_mulDivRoundingUp_revertsIfMulDivOverflows256BitsAfterRoundingUpCase2', [_a, _a + 1, 115792089237316195423570985008687907853269984653042931687443039491902864365164],
    lambda: call(mdu, _a, _a + 1, 115792089237316195423570985008687907853269984653042931687443039491902864365164), REV)

B = 'test/libraries/BitMath.t.sol'
vec(B, 'test_mostSignificantBit_revertsWhenZero', ['mostSignificantBit(0)'], lambda: call(V.most_significant_bit, 0), REV)
vec(B, 'test_mostSignificantBit_one', ['mostSignificantBit(1), 0'], lambda: V.most_significant_bit(1), 0)
vec(B, 'test_mostSignificantBit_two', ['mostSignificantBit(2), 1'], lambda: V.most_significant_bit(2), 1)
vec(B, 'test_mostSignificantBit_powersOfTwo', ['mostSignificantBit(x), i'], lambda: all(V.most_significant_bit(1 << i) == i for i in range(256)), True)
vec(B, 'test_mostSignificantBit_maxUint256', ['type(uint256).max), 255'], lambda: V.most_significant_bit(M256), 255)
vec(B, 'test_leastSignificantBit_revertsWhenZero', ['leastSignificantBit(0)'], lambda: call(V.least_significant_bit, 0), REV)
vec(B, 'test_leastSignificantBit_one', ['leastSignificantBit(1), 0'], lambda: V.least_significant_bit(1), 0)
vec(B, 'test_leastSignificantBit_two', ['leastSignificantBit(2), 1'], lambda: V.least_significant_bit(2), 1)
vec(B, 'test_leastSignificantBit_powersOfTwo', ['leastSignificantBit(x), i'], lambda: all(V.least_significant_bit(1 << i) == i for i in range(256)), True)
vec(B, 'test_leastSignificantBit_maxUint256', ['type(uint256).max), 0'], lambda: V.least_significant_bit(M256), 0)
U = 'test/libraries/UnsafeMath.t.sol'
vec(U, 'test_divRoundingUp_maxInput', ['MAX_UINT256.divRoundingUp(MAX_UINT256), 1'], lambda: V.div_rounding_up(M256, M256), 1)
vec(U, 'test_divRoundingUp_RoundsUp', ['Q128 / 3 + 1', 'Q128.divRoundingUp(3)'], lambda: V.div_rounding_up(Q128, 3), Q128 // 3 + 1)


def body_of(src, fn):
    m = re.search(r'function\s+' + re.escape(fn) + r'\s*\(', src)
    if not m: return None
    i = src.index('{', m.end()); depth = 0
    for j in range(i, len(src)):
        if src[j] == '{': depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0: return src[m.start():j + 1], src[:m.start()].count('\n') + 1
    return None


def run_A(mod=None):
    res = []; srcs = {}
    for file, fn, lits, thunk, exp in A:
        src = srcs.setdefault(file, open(os.path.join(ROOT, file)).read())
        b = body_of(src, fn)
        if b is None: res.append({'file': file, 'fn': fn, 'status': 'vector error: function not in test file'}); continue
        missing = [l for l in lits if l not in b[0]]
        if missing: res.append({'file': file, 'fn': fn, 'line': b[1], 'status': 'vector error: literal not in function body', 'missing': missing}); continue
        try: got = thunk()
        except V.Revert as e: got = REV
        except Exception as e: got = f'exception {type(e).__name__}: {e}'
        res.append({'file': file, 'fn': fn, 'line': b[1], 'status': 'pass' if got == exp else 'FAIL', **({} if got == exp else {'expected': str(exp), 'got': str(got)})})
    return res


# ---------------- (B) fresh integer arithmetic
class R(Exception): pass

def f_muldiv(a, b, d):
    if d == 0: raise R()
    q = a * b // d
    if q > M256: raise R()
    return q

def f_muldiv_up(a, b, d):
    if d == 0: raise R()
    q = -((-a * b) // d)
    if a * b // d > M256: raise R()   # the floor already overflows
    if q > M256: raise R()            # only the increment overflows
    return q

def f_cdiv(x, y): return -((-x) // y)

def f_amount0(pa, pb, L, up):
    if pa > pb: pa, pb = pb, pa
    if pa == 0: raise R()
    n1 = L << 96; n2 = pb - pa
    return f_cdiv(f_muldiv_up(n1, n2, pb), pa) if up else f_muldiv(n1, n2, pb) // pa

def f_amount1(pa, pb, L, up):
    d = abs(pa - pb)
    return f_cdiv(L * d, Q96) if up else L * d // Q96

def f_next0(p, L, amt, add):
    if amt == 0: return p
    n1 = L << 96
    if add:
        prod = amt * p
        if prod <= M256 and n1 + prod <= M256:
            return f_muldiv_up(n1, p, n1 + prod) & U160
        d = n1 // p + amt
        if d > M256: raise R()
        return f_cdiv(n1, d) & U160
    prod = amt * p
    if prod > M256 or not n1 > prod: raise R()
    r = f_muldiv_up(n1, p, n1 - prod)
    if r > U160: raise R()
    return r

def f_next1(p, L, amt, add):
    if add:
        if L == 0: raise R()
        r = p + (amt << 96) // L          # the same quotient on both sides of the source's amount <= uint160 test, unless it overflows
        if amt > U160 and (amt << 96) // L > M256: raise R()
        if r > U160: raise R()
        return r
    q = f_cdiv(amt << 96, L)
    if amt > U160 and q > M256: raise R()
    if not p > q: raise R()
    return p - q

def f_from_input(p, L, amt, z):
    if p == 0 or L == 0: raise R()
    return f_next0(p, L, amt, True) if z else f_next1(p, L, amt, True)

def f_from_output(p, L, amt, z):
    if p == 0 or L == 0: raise R()
    return f_next1(p, L, amt, False) if z else f_next0(p, L, amt, False)

def f_step(pc, pt, L, rem, fee):
    z = pc >= pt
    if rem < 0:
        less = (-rem) * (10 ** 6 - fee) // 10 ** 6
        ain = f_amount0(pt, pc, L, True) if z else f_amount1(pc, pt, L, True)
        if less >= ain:
            pn = pt; f = ain if fee == 10 ** 6 else f_muldiv_up(ain, fee, 10 ** 6 - fee)
        else:
            ain = less; pn = f_from_input(pc, L, less, z); f = -rem - ain
        aout = f_amount1(pn, pc, L, False) if z else f_amount0(pc, pn, L, False)
    else:
        aout = f_amount1(pt, pc, L, False) if z else f_amount0(pc, pt, L, False)
        if rem >= aout: pn = pt
        else: aout = rem; pn = f_from_output(pc, L, aout, z)
        ain = f_amount0(pn, pc, L, True) if z else f_amount1(pc, pn, L, True)
        f = f_muldiv_up(ain, fee, 10 ** 6 - fee)
    return pn, ain, aout, f

def both(vf, ff, *a):
    try: x = vf(*a)
    except V.Revert: x = REV
    try: y = ff(*a)
    except R: y = REV
    return x, y

def run_B(seed=4002, n=200000):
    rnd = random.Random(seed); out = {}; bad = []
    edge_p = [1, 2, MINP, MINP + 1, P11 - 1, P11, P11 + 1, MAXP - 1, MAXP, U160 - 1, U160, 1 << 96, (1 << 128) - 1, 1 << 128, (1 << 159)]
    edge_l = [1, 2, 3, (1 << 64) - 1, 1 << 64, (1 << 127), U128 - 1, U128]
    edge_a = [0, 1, 2, (1 << 96) - 1, 1 << 96, (1 << 128), U160, U160 + 1, (1 << 255) - 1, 1 << 255, M256 - 1, M256]
    def rp(): return rnd.choice(edge_p) if rnd.random() < .3 else max(1, rnd.getrandbits(rnd.choice((33, 64, 96, 97, 128, 160))))
    def rl(): return rnd.choice(edge_l) if rnd.random() < .3 else max(1, rnd.getrandbits(rnd.choice((1, 8, 64, 100, 128))))
    def ra(): return rnd.choice(edge_a) if rnd.random() < .3 else rnd.getrandbits(rnd.choice((1, 8, 64, 96, 128, 160, 161, 200, 256)))
    def cmp(name, vf, ff, args):
        c = out.setdefault(name, {'cases': 0, 'mismatch': 0, 'reverts': 0, 'wide': 0})
        x, y = both(vf, ff, *args); c['cases'] += 1; c['reverts'] += x == REV
        if x != y:
            c['mismatch'] += 1
            if len(bad) < 200: bad.append({'fn': name, 'args': [str(a) for a in args], 'v4math': str(x), 'fresh': str(y)})
    # exhaustive edge grid first, then random
    for p in edge_p:
        for l in edge_l:
            for a in edge_a:
                for z in (True, False):
                    cmp('getNextSqrtPriceFromInput', V.next_price_from_input, f_from_input, (p, l, a, z))
                    cmp('getNextSqrtPriceFromOutput', V.next_price_from_output, f_from_output, (p, l, a, z))
            for q in edge_p:
                for up in (True, False):
                    cmp('getAmount0Delta', V.amount0_delta, f_amount0, (p, q, l, up)); cmp('getAmount1Delta', V.amount1_delta, f_amount1, (p, q, l, up))
                for a in edge_a:
                    for fee in (0, 1, 3000, 999999, 10 ** 6):
                        for sgn in (1, -1):
                            rem = sgn * min(a, 1 << 255) if sgn < 0 else min(a, (1 << 255) - 1)
                            cmp('computeSwapStep', V.compute_swap_step, f_step, (p, q, l, rem, fee))
    for _ in range(n):
        a = rnd.getrandbits(rnd.choice((64, 128, 200, 256))); b = rnd.getrandbits(rnd.choice((64, 128, 200, 256))); d = rnd.getrandbits(rnd.choice((1, 64, 128, 200, 256)))
        if rnd.random() < .2: a, b, d = rnd.choice((M256, M256 - 1, Q128, 1 << 255)), rnd.choice((M256, M256 - 1, Q128, 1 << 255, 3)), rnd.choice((M256, M256 - 1, Q128, 1 << 255, 3, 1, 0))
        c = out.setdefault('mulDiv', {'cases': 0, 'mismatch': 0, 'reverts': 0, 'wide': 0}); c['wide'] += (a * b) >> 256 != 0
        cmp('mulDiv', V.mul_div, f_muldiv, (a, b, d)); cmp('mulDivRoundingUp', V.mul_div_rounding_up, f_muldiv_up, (a, b, d))
        p, q, l, am = rp(), rp(), rl(), ra()
        z = rnd.random() < .5
        cmp('getNextSqrtPriceFromInput', V.next_price_from_input, f_from_input, (p, l, am, z))
        cmp('getNextSqrtPriceFromOutput', V.next_price_from_output, f_from_output, (p, l, am, z))
        cmp('getAmount0Delta', V.amount0_delta, f_amount0, (p, q, l, z)); cmp('getAmount1Delta', V.amount1_delta, f_amount1, (p, q, l, z))
        rem = rnd.choice((1, -1)) * min(am, (1 << 255) - 1)
        cmp('computeSwapStep', V.compute_swap_step, f_step, (p, q, l, rem, rnd.choice((0, 1, 100, 500, 3000, 10000, 999999, 10 ** 6, rnd.randrange(10 ** 6)))))
    # tick prices against sqrt(1.0001^tick) * 2^96 at 90 digits
    decimal.getcontext().prec = 90
    base = decimal.Decimal(10001) / decimal.Decimal(10000); two96 = decimal.Decimal(1 << 96)
    ticks = sorted(set([MIN_TICK, MIN_TICK + 1, -1, 0, 1, MAX_TICK - 1, MAX_TICK] + [s * 50 * (1 << k) for k in range(15) for s in (1, -1) if 50 * (1 << k) <= MAX_TICK]
                       + [s * (1 << k) for k in range(20) for s in (1, -1)] + [rnd.randrange(MIN_TICK, MAX_TICK + 1) for _ in range(3000)]))
    worst = decimal.Decimal(0); wt = None
    for t in ticks:
        exact = (base ** t).sqrt() * two96
        got = decimal.Decimal(V.get_sqrt_price_at_tick(t))
        rel = abs(got - exact) / exact
        if rel > worst: worst, wt = rel, t
    out['getSqrtPriceAtTick'] = {'ticks': len(ticks), 'worstRelativeError': f'{worst:.3e}', 'atTick': wt, 'bound': '1e-6 is the tolerance of the authors own JavaScript comparison (test_getSqrtPriceAtTick_matchesJavaScriptImplByOneHundrethOfABip)',
                                 'mismatch': int(worst > decimal.Decimal('1e-6'))}
    # getTickAtSqrtPrice against its definition by binary search on the price function (monotone over the whole range, checked in full below)
    prev = 0; mono = True
    for t in range(MIN_TICK, MAX_TICK + 1):
        p = V.get_sqrt_price_at_tick(t); mono &= p > prev; prev = p
    c = {'cases': 0, 'mismatch': 0}
    def by_search(p):
        lo, hi = MIN_TICK, MAX_TICK
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if V.get_sqrt_price_at_tick(mid) <= p: lo = mid
            else: hi = mid - 1
        return lo
    for _ in range(20000):
        r = rnd.random()
        if r < .3: t = rnd.randrange(MIN_TICK, MAX_TICK); p = V.get_sqrt_price_at_tick(t) + rnd.choice((-1, 0, 1))
        elif r < .4: p = rnd.choice((MINP, MINP + 1, MAXP - 1, MAXP - 2, P11, P11 - 1, P11 + 1))
        else: p = rnd.randrange(MINP, MAXP) if rnd.random() < .5 else max(MINP, min(MAXP - 1, rnd.getrandbits(rnd.randrange(33, 161))))
        if not MINP <= p < MAXP: continue
        c['cases'] += 1
        if V.get_tick_at_sqrt_price(p) != by_search(p):
            c['mismatch'] += 1
            if len(bad) < 200: bad.append({'fn': 'getTickAtSqrtPrice', 'args': [str(p)], 'v4math': str(V.get_tick_at_sqrt_price(p)), 'fresh': str(by_search(p))})
    c['priceStrictlyIncreasingOverAllTicks'] = mono
    out['getTickAtSqrtPrice'] = c
    return out, bad


if __name__ == '__main__':
    a = run_A(); fresh, bad = run_B()
    import collections
    summ = {'authorsVectors': {'total': len(a), **dict(collections.Counter(r['status'].split(':')[0] for r in a))}, 'fresh': fresh, 'seed': 4002}
    json.dump({'summary': summ, 'authorsVectors': a, 'freshMismatches': bad}, open(os.path.join(W, 'out', 'v4math-vectors.json'), 'w'), indent=1)
    print(json.dumps(summ, indent=1))
    for r in a:
        if r['status'] != 'pass': print(r)
    print(bad[:5])
