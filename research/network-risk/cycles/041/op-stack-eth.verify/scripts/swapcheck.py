"""Independent integer transcription of a single-step exact-input zeroForOne swap (no tick crossed),
written from src/libraries/SwapMath.sol, SqrtPriceMath.sol and Pool.sol. Inputs: proven words at T-1."""
import json, sys
r = json.load(open(sys.argv[1])); pre = r["pool"]["160230317"]; post = r["pool"]["160230318"]
Q96 = 1 << 96; Q128 = 1 << 128
P = pre["slot0"]["sqrtPriceX96"]; L = pre["liquidity"]; lp = pre["slot0"]["lpFee"]; pf = pre["slot0"]["protocolFee"] & 0xfff
fee = pf + lp - (pf * lp) // 1_000_000           # swap fee in pips (ProtocolFeeLibrary.calculateSwapFee)
amountIn = 110890686663312                       # |amount0| from the Swap log
less = amountIn * (1_000_000 - fee) // 1_000_000
num1 = L << 96
def cdiv(a, b): return -(-a // b)
newP = cdiv(num1 * P, num1 + less * P)           # getNextSqrtPriceFromAmount0RoundingUp, add branch
amtIn = cdiv(cdiv(num1 * (P - newP), newP), P)    # getAmount0Delta roundUp: divRoundingUp(mulDivRoundingUp(num1, diff, newP), P)
feeAmt = amountIn - amtIn                        # exact input, target not reached: fee = remaining - amountIn
amtOut = L * (P - newP) // Q96                   # getAmount1Delta roundDown
protoFee = amountIn * pf // 1_000_000             # Pool.swap: protocol fee on the step's amountIn + fee
lpFeeAmt = feeAmt - protoFee
fg0 = pre["fg0"] + lpFeeAmt * Q128 // L
print(json.dumps({"fee": fee, "newSqrtP": newP, "provenPost": post["slot0"]["sqrtPriceX96"], "sqrtMatch": newP == post["slot0"]["sqrtPriceX96"],
  "amountOut1": amtOut, "logAmount1": 182089, "outMatch": amtOut == 182089, "amountInUsed": amtIn, "feeAmt": feeAmt,
  "fg0": fg0, "provenFg0": post["fg0"], "fg0Match": fg0 == post["fg0"], "fg1Unchanged": pre["fg1"] == post["fg1"], "LUnchanged": pre["liquidity"] == post["liquidity"]}, indent=1))
