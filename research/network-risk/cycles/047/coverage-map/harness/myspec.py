# Cycle 47 mutant set: draft spec (cycles/045) re-read line by line against src/, trimmed to ~136, plus additions.
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
import spec as _d
KEEP_B = [50,51,52,53,54,55,56,57,58,59,63,64,65,66,67,71,72,73,74,76,77,81,85,86,88,96]
KEEP_C = [104,105,106,107,109,111,113] + list(range(115,128)) + [129,130,131,132]
KEEP_D = [133,134,137,139,141,143,144,146,147,150,151,153,154,157,163]
KEEP = set(range(1,50)) | set(KEEP_B) | set(KEEP_C) | set(KEEP_D) | set(range(164,180))
M = []
for i, m in enumerate(_d.M):
    if (i + 1) in KEEP:
        m = dict(m); m['draft_id'] = 'M%03d' % (i + 1)
        # PoolManager.sol and the transient libraries always run in both modes
        if m['file'] in ('PoolManager.sol','libraries/Lock.sol','libraries/NonzeroDeltaCount.sol','libraries/CurrencyReserves.sol','libraries/CurrencyDelta.sol'):
            m['iso'] = True
        M.append(m)
def add(cat, file, anchor, edits, nth=0, iso=False, note=''):
    M.append(dict(cat=cat, file=file, anchor=anchor, nth=nth, edits=edits, iso=iso, note=note, draft_id=None))
# additions (not in draft)
add('a','PoolManager.sol','if (delta == 0) return;',[(0,None,'')],iso=True,note='_accountDelta zero-delta early return deleted')
add('b','libraries/SafeCast.sol','if (x >= 1 << 127) SafeCastOverflow',[(0,'x >= 1 << 127','x > 1 << 127')],note='toInt128(uint256) bound non-strict->strict')
add('b','libraries/SqrtPriceMath.sol','gt(numerator1, product)',[(0,'gt(numerator1, product)','iszero(lt(numerator1, product))')],note='PriceOverflow guard strict->non-strict')
add('c','libraries/Pool.sol','state.feeGrowthGlobal0X128 += UnsafeMath.simpleMulDiv(amount0, FixedPoint128.Q128, liquidity);',[(0,'UnsafeMath.simpleMulDiv(amount0, FixedPoint128.Q128, liquidity)','UnsafeMath.divRoundingUp(amount0 * FixedPoint128.Q128, liquidity)')],note='donate fee growth rounded up')
add('c','libraries/Pool.sol','UnsafeMath.simpleMulDiv(step.feeAmount, FixedPoint128.Q128, result.liquidity);',[(0,'UnsafeMath.simpleMulDiv(step.feeAmount, FixedPoint128.Q128, result.liquidity)','UnsafeMath.divRoundingUp(step.feeAmount * FixedPoint128.Q128, result.liquidity)')],note='swap fee growth rounded up')
add('c','libraries/TickMath.sol','sqrtPriceX96 := shr(32, add(price, sub(shl(32, 1), 1)))',[(0,'shr(32, add(price, sub(shl(32, 1), 1)))','shr(32, price)')],note='getSqrtPriceAtTick round-up removed')
