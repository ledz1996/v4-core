// Canary expected values, route 1: exact rational arithmetic with BigInt, written from src/ for this sequence only.
// It does not use the 512 bit algorithm of FullMath; mulDiv is floor(a*b/d) on unbounded integers.
// Sequence in a fresh hookless pool (currency0 native, any currency1, fee 3000, tickSpacing 32767):
//   T1 initialize at the price of tick 851941              (src/PoolManager.sol:117-142)
//   T2 modifyLiquidity [851942, 884709], liquidityDelta L  (src/libraries/Pool.sol:205-217)
//   T3 swap oneForZero, amountSpecified -2000, limit MAX_SQRT_PRICE-1   (site B: src/libraries/SqrtPriceMath.sol:250-252)
//   T4 donate(1, 1)                                         (src/libraries/Pool.sol:466-480)
//   T5 swap zeroForOne, amountSpecified +1000, limit MIN_SQRT_PRICE+1   (exact output: src/libraries/SwapMath.sol:88-104)
const Q96 = 1n << 96n, Q128 = 1n << 128n, U256 = (1n << 256n) - 1n;
const MIN_SQRT_PRICE = 4295128739n, MAX_SQRT_PRICE = 1461446703485210103287273052203988822378723970342n;
function sqrtPriceAtTick(tick) {           // src/libraries/TickMath.sol:57-113
  const abs = BigInt(tick < 0 ? -tick : tick);
  const C = [0xfffcb933bd6fad37aa2d162d1a594001n, 0xfff97272373d413259a46990580e213an, 0xfff2e50f5f656932ef12357cf3c7fdccn, 0xffe5caca7e10e4e61c3624eaa0941cd0n,
    0xffcb9843d60f6159c9db58835c926644n, 0xff973b41fa98c081472e6896dfb254c0n, 0xff2ea16466c96a3843ec78b326b52861n, 0xfe5dee046a99a2a811c461f1969c3053n,
    0xfcbe86c7900a88aedcffc83b479aa3a4n, 0xf987a7253ac413176f2b074cf7815e54n, 0xf3392b0822b70005940c7a398e4b70f3n, 0xe7159475a2c29b7443b29c7fa6e889d9n,
    0xd097f3bdfd2022b8845ad8f792aa5825n, 0xa9f746462d870fdf8a65dc1f90e061e5n, 0x70d869a156d2a1b890bb3df62baf32f7n, 0x31be135f97d08fd981231505542fcfa6n,
    0x9aa508b5b7a84e1c677de54f3e99bc9n, 0x5d6af8dedb81196699c329225ee604n, 0x2216e584f5fa1ea926041bedfe98n, 0x48a170391f7dc42444e8fa2n];
  let price = Q128;
  for (let i = 0; i < 20; i++) if ((abs >> BigInt(i)) & 1n) price = (price * C[i]) >> 128n;
  if (tick > 0) price = U256 / price;
  return (price + (1n << 32n) - 1n) >> 32n;
}
const ceilDiv = (a, b) => (a + b - 1n) / b;
const amount0Delta = (pa, pb, L, up) => { if (pa > pb) [pa, pb] = [pb, pa]; const n1 = L << 96n, n2 = pb - pa;
  return up ? ceilDiv(ceilDiv(n1 * n2, pb), pa) : ((n1 * n2) / pb) / pa; };          // SqrtPriceMath.sol:187-209
const amount1Delta = (pa, pb, L, up) => { const d = pa > pb ? pa - pb : pb - pa; return up ? ceilDiv(L * d, Q96) : (L * d) / Q96; };  // :234-254
const LO = 26 * 32767, HI = 27 * 32767, FEE = 3000n, MAXFEE = 1000000n;
const P0 = sqrtPriceAtTick(LO - 1), PLO = sqrtPriceAtTick(LO), PHI = sqrtPriceAtTick(HI);
const L = ceilDiv(1n << 256n, PHI - PLO);
const out = { key: { currency0: '0x0000000000000000000000000000000000000000', fee: 3000, tickSpacing: 32767, hooks: '0x0000000000000000000000000000000000000000' },
  tickLower: LO, tickUpper: HI, liquidityDelta: L.toString() };
out.T1 = { sqrtPriceX96: P0.toString(), tickArg: LO - 1 };
out.T2 = { amount0Owed: amount0Delta(PLO, PHI, L, true).toString(), amount1Owed: '0' };
// T3, step 1: liquidity 0 from P0 to PLO, nothing moves; cross tick LO, liquidity = L. Step 2: exact input against target PHI.
{
  const rem = 2000n, less = (rem * (MAXFEE - FEE)) / MAXFEE;              // SwapMath.sol:64-65
  const toTarget = amount1Delta(PLO, PHI, L, true);                         // the wide word of site B
  if (!(L * (PHI - PLO) >= (1n << 256n))) throw new Error('not wide');
  if (less >= toTarget) throw new Error('target branch');
  const next = PLO + (less << 96n) / L;                                      // SqrtPriceMath.sol:93-100 (amount <= uint160 max)
  const fee = rem - less, aout = amount0Delta(PLO, next, L, false);
  out.T3 = { wideWord_amountInToTarget: toTarget.toString(), wideProductBits: (L * (PHI - PLO)).toString(2).length, amountRemainingLessFee: less.toString(),
    swapLog: { amount0: aout.toString(), amount1: (-rem).toString(), sqrtPriceX96: next.toString(), liquidity: L.toString(), fee: 3000 },
    feeGrowthGlobal0X128: '0', feeGrowthGlobal1X128: ((fee * Q128) / L).toString(), priceIfWordWereBelowRemaining: PHI.toString() };
  out._p3 = next; out._fg1 = (fee * Q128) / L;
}
// T4 donate(1,1)
{
  const inc = Q128 / L;                                                     // Pool.sol:473-478, UnsafeMath.simpleMulDiv
  out.T4 = { increment: inc.toString(), feeGrowthGlobal0X128: inc.toString(), feeGrowthGlobal1X128: (out._fg1 + inc).toString() };
  out._fg0 = inc; out._fg1 = out._fg1 + inc;
}
// T5 exact output 1000 of currency1, zeroForOne, target PLO (initialized tick at the current tick)
{
  const P = out._p3, want = 1000n;
  const outToTarget = amount1Delta(PLO, P, L, false);                       // SwapMath.sol:88-90
  if (want >= outToTarget) throw new Error('would reach target');
  const q = ceilDiv(want << 96n, L);                                         // SqrtPriceMath.sol:103-104
  const next = P - q;
  const ain = amount0Delta(next, P, L, true);                               // SwapMath.sol:100-101
  const fee = ceilDiv(ain * FEE, MAXFEE - FEE);                              // SwapMath.sol:103
  out.T5 = { amountOutToTarget: outToTarget.toString(), swapLog: { amount0: (-(ain + fee)).toString(), amount1: want.toString(), sqrtPriceX96: next.toString(), liquidity: L.toString(), fee: 3000 },
    amountIn: ain.toString(), feeAmount: fee.toString(), feeGrowthGlobal0X128: (out._fg0 + (fee * Q128) / L).toString(), feeGrowthGlobal1X128: out._fg1.toString() };
}
delete out._p3; delete out._fg0; delete out._fg1;
console.log(JSON.stringify(out, null, 1));
