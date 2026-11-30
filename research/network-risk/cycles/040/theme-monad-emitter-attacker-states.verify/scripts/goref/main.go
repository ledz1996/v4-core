// Verifier's reference for the pool math, written from src/libraries of this repository
// (SqrtPriceMath.sol, SwapMath.sol, FullMath.sol, TickMath.sol, TickBitmap.sol, Pool.sol, UnsafeMath.sol,
// ProtocolFeeLibrary.sol, LiquidityMath.sol). Standard library only (math/big). It shares no code with
// tools/opdiff/pyevm.py, v4math.py or the researcher's scripts; none of them was read before this was written.
package main

import (
	"encoding/json"
	"fmt"
	"math/big"
	"os"
)

var (
	zero  = big.NewInt(0)
	one   = big.NewInt(1)
	two   = big.NewInt(2)
	W     = new(big.Int).Lsh(one, 256)
	MASK  = new(big.Int).Sub(W, one)
	Q96   = new(big.Int).Lsh(one, 96)
	Q128  = new(big.Int).Lsh(one, 128)
	M160  = new(big.Int).Sub(new(big.Int).Lsh(one, 160), one)
	MINSP = bi("4295128739")
	MAXSP = bi("1461446703485210103287273052203988822378723970342")
)

// fault switches, used only by the planted fault runs of the harness
var faultRound, faultWide, faultWideShift, faultDonate bool

type revertErr struct{ why string }

func rv(s string) { panic(revertErr{s}) }

func bi(s string) *big.Int {
	v, ok := new(big.Int).SetString(s, 0)
	if !ok {
		panic("bad int " + s)
	}
	return v
}
func n(x *big.Int) *big.Int           { return new(big.Int).Set(x) }
func wrap(x *big.Int) *big.Int        { return new(big.Int).And(x, MASK) } // big.Int And on negatives is two's complement
func add(a, b *big.Int) *big.Int      { return wrap(new(big.Int).Add(a, b)) }
func sub(a, b *big.Int) *big.Int      { return wrap(new(big.Int).Sub(a, b)) }
func mul(a, b *big.Int) *big.Int      { return wrap(new(big.Int).Mul(a, b)) }
func shl(a *big.Int, k uint) *big.Int { return wrap(new(big.Int).Lsh(a, k)) }
func shr(a *big.Int, k uint) *big.Int { return new(big.Int).Rsh(a, k) }
func div(a, b *big.Int) *big.Int { // EVM DIV
	if b.Sign() == 0 {
		return big.NewInt(0)
	}
	return new(big.Int).Quo(a, b)
}
func mod(a, b *big.Int) *big.Int {
	if b.Sign() == 0 {
		return big.NewInt(0)
	}
	return new(big.Int).Rem(a, b)
}
func mulmod(a, b, m *big.Int) *big.Int {
	if m.Sign() == 0 {
		return big.NewInt(0)
	}
	return new(big.Int).Rem(new(big.Int).Mul(a, b), m)
}
func b2i(b bool) *big.Int {
	if b {
		return big.NewInt(1)
	}
	return big.NewInt(0)
}
func signed(x *big.Int) *big.Int { // uint256 word -> int256
	if x.Bit(255) == 1 {
		return new(big.Int).Sub(x, W)
	}
	return n(x)
}

var wideCount, narrowCount int // how often mulDiv took the 512 bit path, for the branch report
var wideSites []string

// FullMath.mulDiv, src/libraries/FullMath.sol:14-102, transcribed statement by statement,
// then checked against the exact quotient.
func mulDivSite(a, b, den *big.Int, site string) *big.Int {
	prod0 := mul(a, b)
	mm := mulmod(a, b, MASK)
	prod1 := sub(sub(mm, prod0), b2i(mm.Cmp(prod0) < 0))
	if !(den.Cmp(prod1) > 0) {
		rv("mulDiv require")
	}
	var result *big.Int
	if prod1.Sign() == 0 {
		narrowCount++
		result = div(prod0, den)
	} else {
		wideCount++
		wideSites = append(wideSites, site)
		remainder := mulmod(a, b, den)
		prod1 = sub(prod1, b2i(remainder.Cmp(prod0) > 0))
		prod0 = sub(prod0, remainder)
		d := n(den)
		twos := new(big.Int).And(sub(zero, d), d)
		d = div(d, twos)
		prod0 = div(prod0, twos)
		twos = add(div(sub(zero, twos), twos), one)
		prod0 = new(big.Int).Or(prod0, mul(prod1, twos))
		inv := new(big.Int).Xor(mul(big.NewInt(3), d), two)
		for i := 0; i < 6; i++ {
			inv = mul(inv, sub(two, mul(d, inv)))
		}
		result = mul(prod0, inv)
	}
	exact := new(big.Int).Quo(new(big.Int).Mul(a, b), den)
	if exact.Cmp(result) != 0 {
		panic(fmt.Sprintf("reference self check failed: mulDiv transcription %s != exact %s", result, exact))
	}
	return result
}
func mulDiv(a, b, den *big.Int) *big.Int { return mulDivSite(a, b, den, "other") }
func mulDivRoundingUp(a, b, den *big.Int) *big.Int {
	r := mulDiv(a, b, den)
	if mulmod(a, b, den).Sign() != 0 {
		r = add(r, one)
		if r.Sign() == 0 {
			rv("mulDivRoundingUp overflow")
		}
	}
	return r
}
func divRoundingUp(x, y *big.Int) *big.Int { return add(div(x, y), b2i(mod(x, y).Sign() > 0)) }

func toUint160(x *big.Int) *big.Int {
	if x.Cmp(M160) > 0 {
		rv("SafeCastOverflow160")
	}
	return x
}
func toInt128(x *big.Int) *big.Int { // x is a signed value
	lim := new(big.Int).Lsh(one, 127)
	if x.Cmp(lim) >= 0 || x.Cmp(new(big.Int).Neg(lim)) < 0 {
		rv("SafeCastOverflow128")
	}
	return x
}
func u256ToInt256(x *big.Int) *big.Int {
	if x.Bit(255) == 1 {
		rv("SafeCastOverflow256")
	}
	return x
}

// SqrtPriceMath.sol:31-74
func nextFromAmount0RoundingUp(sp, liq, amount *big.Int, addf bool) *big.Int {
	if amount.Sign() == 0 {
		return n(sp)
	}
	numerator1 := shl(liq, 96)
	if addf {
		product := mul(amount, sp)
		if div(product, amount).Cmp(sp) == 0 {
			den := add(numerator1, product)
			if den.Cmp(numerator1) >= 0 {
				return new(big.Int).And(mulDivRoundingUp(numerator1, sp, den), M160)
			}
		}
		// checked addition at SqrtPriceMath.sol:52
		s := new(big.Int).Add(div(numerator1, sp), amount)
		if s.Cmp(MASK) > 0 {
			rv("panic 0x11")
		}
		return new(big.Int).And(divRoundingUp(numerator1, s), M160)
	}
	product := mul(amount, sp)
	if !(div(product, amount).Cmp(sp) == 0 && numerator1.Cmp(product) > 0) {
		rv("PriceOverflow")
	}
	den := sub(numerator1, product)
	return toUint160(mulDivRoundingUp(numerator1, sp, den))
}

// SqrtPriceMath.sol:86-120
func nextFromAmount1RoundingDown(sp, liq, amount *big.Int, addf bool) *big.Int {
	if addf {
		var q *big.Int
		if amount.Cmp(M160) <= 0 {
			if liq.Sign() == 0 {
				rv("panic 0x12")
			}
			q = div(shl(amount, 96), liq)
		} else {
			q = mulDiv(amount, Q96, liq)
		}
		s := new(big.Int).Add(sp, q)
		if s.Cmp(MASK) > 0 {
			rv("panic 0x11")
		}
		return toUint160(s)
	}
	var q *big.Int
	if amount.Cmp(M160) <= 0 {
		q = divRoundingUp(shl(amount, 96), liq)
	} else {
		q = mulDivRoundingUp(amount, Q96, liq)
	}
	if !(sp.Cmp(q) > 0) {
		rv("NotEnoughLiquidity")
	}
	return sub(sp, q)
}
func nextFromInput(sp, liq, amountIn *big.Int, zeroForOne bool) *big.Int {
	if sp.Sign() == 0 || liq.Sign() == 0 {
		rv("InvalidPriceOrLiquidity")
	}
	if zeroForOne {
		return nextFromAmount0RoundingUp(sp, liq, amountIn, true)
	}
	return nextFromAmount1RoundingDown(sp, liq, amountIn, true)
}
func nextFromOutput(sp, liq, amountOut *big.Int, zeroForOne bool) *big.Int {
	if sp.Sign() == 0 || liq.Sign() == 0 {
		rv("InvalidPriceOrLiquidity")
	}
	if zeroForOne {
		return nextFromAmount1RoundingDown(sp, liq, amountOut, false)
	}
	return nextFromAmount0RoundingUp(sp, liq, amountOut, false)
}

// SqrtPriceMath.sol:188-211
func amount0Delta(a, b, liq *big.Int, roundUp bool) *big.Int {
	if a.Cmp(b) > 0 {
		a, b = b, a
	}
	if a.Sign() == 0 {
		rv("InvalidPrice")
	}
	numerator1 := shl(liq, 96)
	numerator2 := sub(b, a)
	if roundUp {
		return divRoundingUp(mulDivRoundingUp(numerator1, numerator2, b), a)
	}
	return div(mulDiv(numerator1, numerator2, b), a)
}

// SqrtPriceMath.sol:234-254
func amount1Delta(a, b, liq *big.Int, roundUp bool) *big.Int {
	numerator := new(big.Int).Abs(new(big.Int).Sub(a, b))
	r := mulDivSite(liq, numerator, Q96, "getAmount1Delta")
	if faultWide && new(big.Int).Mul(liq, numerator).Cmp(W) >= 0 {
		r = sub(r, new(big.Int).Lsh(one, 33))
	}
	if faultWideShift && new(big.Int).Mul(liq, numerator).Cmp(W) >= 0 {
		r = shr(r, 64)
	}
	up := mulmod(liq, numerator, Q96).Sign() > 0 && roundUp
	if faultRound {
		up = !up
	}
	return add(r, b2i(up))
}

// SwapMath.sol:51-107
func computeSwapStep(cur, target, liq, amountRemaining *big.Int, feePips int64) (next, amountIn, amountOut, feeAmount *big.Int) {
	fee := big.NewInt(feePips)
	MAXFEE := big.NewInt(1000000)
	zeroForOne := cur.Cmp(target) >= 0
	exactIn := amountRemaining.Sign() < 0
	if exactIn {
		absRem := new(big.Int).Neg(amountRemaining)
		less := mulDiv(absRem, new(big.Int).Sub(MAXFEE, fee), MAXFEE)
		if zeroForOne {
			amountIn = amount0Delta(target, cur, liq, true)
		} else {
			amountIn = amount1Delta(cur, target, liq, true)
		}
		if less.Cmp(amountIn) >= 0 {
			next = n(target)
			if fee.Cmp(MAXFEE) == 0 {
				feeAmount = n(amountIn)
			} else {
				feeAmount = mulDivRoundingUp(amountIn, fee, new(big.Int).Sub(MAXFEE, fee))
			}
		} else {
			amountIn = less
			next = nextFromInput(cur, liq, less, zeroForOne)
			feeAmount = sub(absRem, amountIn)
		}
		if zeroForOne {
			amountOut = amount1Delta(next, cur, liq, false)
		} else {
			amountOut = amount0Delta(cur, next, liq, false)
		}
	} else {
		if zeroForOne {
			amountOut = amount1Delta(target, cur, liq, false)
		} else {
			amountOut = amount0Delta(cur, target, liq, false)
		}
		if amountRemaining.Cmp(amountOut) >= 0 {
			next = n(target)
		} else {
			amountOut = n(amountRemaining)
			next = nextFromOutput(cur, liq, amountOut, zeroForOne)
		}
		if zeroForOne {
			amountIn = amount0Delta(next, cur, liq, true)
		} else {
			amountIn = amount1Delta(cur, next, liq, true)
		}
		feeAmount = mulDivRoundingUp(amountIn, fee, new(big.Int).Sub(MAXFEE, fee))
	}
	return
}

var ratios = []string{
	"0xfff97272373d413259a46990580e213a", "0xfff2e50f5f656932ef12357cf3c7fdcc", "0xffe5caca7e10e4e61c3624eaa0941cd0",
	"0xffcb9843d60f6159c9db58835c926644", "0xff973b41fa98c081472e6896dfb254c0", "0xff2ea16466c96a3843ec78b326b52861",
	"0xfe5dee046a99a2a811c461f1969c3053", "0xfcbe86c7900a88aedcffc83b479aa3a4", "0xf987a7253ac413176f2b074cf7815e54",
	"0xf3392b0822b70005940c7a398e4b70f3", "0xe7159475a2c29b7443b29c7fa6e889d9", "0xd097f3bdfd2022b8845ad8f792aa5825",
	"0xa9f746462d870fdf8a65dc1f90e061e5", "0x70d869a156d2a1b890bb3df62baf32f7", "0x31be135f97d08fd981231505542fcfa6",
	"0x9aa508b5b7a84e1c677de54f3e99bc9", "0x5d6af8dedb81196699c329225ee604", "0x2216e584f5fa1ea926041bedfe98",
	"0x48a170391f7dc42444e8fa2",
}

// TickMath.sol:57-114
func sqrtPriceAtTick(tick int64) *big.Int {
	abs := tick
	if abs < 0 {
		abs = -abs
	}
	if abs > 887272 {
		rv("InvalidTick")
	}
	price := n(Q128)
	if abs&1 != 0 {
		price = bi("0xfffcb933bd6fad37aa2d162d1a594001")
	}
	for i, r := range ratios {
		if abs&(int64(2)<<uint(i)) != 0 {
			price = shr(mul(price, bi(r)), 128)
		}
	}
	if tick > 0 {
		price = div(MASK, price)
	}
	return shr(add(price, big.NewInt(0xffffffff)), 32)
}

// TickMath.sol:121-237
func tickAtSqrtPrice(sp *big.Int) int64 {
	if sp.Cmp(MINSP) < 0 || sp.Cmp(MAXSP) >= 0 {
		rv("InvalidSqrtPrice")
	}
	price := shl(sp, 32)
	msb := price.BitLen() - 1
	var r *big.Int
	if msb >= 128 {
		r = shr(price, uint(msb-127))
	} else {
		r = shl(price, uint(127-msb))
	}
	log2 := new(big.Int).Lsh(big.NewInt(int64(msb)-128), 64) // signed
	for i := 63; i >= 50; i-- {
		r = shr(mul(r, r), 127)
		f := shr(r, 128)
		log2 = new(big.Int).Or(log2, new(big.Int).Lsh(f, uint(i))) // Or on negative big.Int is two's complement
		if i > 50 {
			r = shr(r, uint(f.Uint64()))
		}
	}
	lsq := new(big.Int).Mul(log2, bi("255738958999603826347141"))
	tl := new(big.Int).Rsh(new(big.Int).Sub(lsq, bi("3402992956809132418596140100660247210")), 128) // Rsh floors like SAR
	th := new(big.Int).Rsh(new(big.Int).Add(lsq, bi("291339464771989622907027621153398088495")), 128)
	if tl.Cmp(th) == 0 {
		return tl.Int64()
	}
	if sqrtPriceAtTick(th.Int64()).Cmp(sp) <= 0 {
		return th.Int64()
	}
	return tl.Int64()
}

type TickInfo struct {
	Net string `json:"net"`
}
type Scenario struct {
	Op             string              `json:"op"`
	Slot0          string              `json:"slot0"`
	Liquidity      string              `json:"liquidity"`
	Fg0            string              `json:"fg0"`
	Fg1            string              `json:"fg1"`
	Bitmap         map[string]string   `json:"bitmap"`
	Ticks          map[string]TickInfo `json:"ticks"`
	TickSpacing    int64               `json:"tickSpacing"`
	ZeroForOne     bool                `json:"zeroForOne"`
	Amount         string              `json:"amountSpecified"`
	Limit          string              `json:"sqrtPriceLimit"`
	Amount0        string              `json:"amount0"`
	Amount1        string              `json:"amount1"`
	TickLower      int64               `json:"tickLower"`
	TickUpper      int64               `json:"tickUpper"`
	LiqDelta       string              `json:"liquidityDelta"`
	Tick           int64               `json:"tick"`
	SqrtPrice      string              `json:"sqrtPrice"`
	FaultRound     bool                `json:"faultRound"`
	FaultWide      bool                `json:"faultWide"`
	FaultWideShift bool                `json:"faultWideShift"`
	FaultDonate    bool                `json:"faultDonate"`
	A              string              `json:"a"`
	B              string              `json:"b"`
	D              string              `json:"d"`
}

func floorDiv(a, b int64) int64 {
	q := a / b
	if (a%b != 0) && ((a < 0) != (b < 0)) {
		q--
	}
	return q
}

// TickBitmap.sol:77-121
func nextInit(bm map[string]string, tick, spacing int64, lte bool) (int64, bool) {
	compressed := floorDiv(tick, spacing)
	word := func(pos int64) *big.Int {
		if s, ok := bm[fmt.Sprint(pos)]; ok {
			return bi(s)
		}
		return big.NewInt(0)
	}
	if lte {
		wp := compressed >> 8
		bp := uint(compressed & 0xff)
		mask := shr(MASK, 255-bp)
		masked := new(big.Int).And(word(wp), mask)
		if masked.Sign() != 0 {
			return (compressed - int64(bp-uint(masked.BitLen()-1))) * spacing, true
		}
		return (compressed - int64(bp)) * spacing, false
	}
	compressed++
	wp := compressed >> 8
	bp := uint(compressed & 0xff)
	mask := new(big.Int).Xor(MASK, new(big.Int).Sub(new(big.Int).Lsh(one, bp), one))
	masked := new(big.Int).And(word(wp), mask)
	if masked.Sign() != 0 {
		return (compressed + int64(masked.TrailingZeroBits()-bp)) * spacing, true
	}
	return (compressed + int64(255-bp)) * spacing, false
}

func packDelta(a0, a1 *big.Int) string {
	m128 := new(big.Int).Sub(Q128, one)
	hi := new(big.Int).And(a0, m128) // And on negative gives two's complement low bits
	lo := new(big.Int).And(a1, m128)
	return fmt.Sprintf("0x%064x", new(big.Int).Or(new(big.Int).Lsh(hi, 128), lo))
}

func run(s Scenario) (out map[string]interface{}) {
	out = map[string]interface{}{}
	defer func() {
		if r := recover(); r != nil {
			if e, ok := r.(revertErr); ok {
				out = map[string]interface{}{"revert": e.why}
				return
			}
			panic(r)
		}
	}()
	faultRound, faultWide, faultWideShift, faultDonate = s.FaultRound, s.FaultWide, s.FaultWideShift, s.FaultDonate
	wideCount, narrowCount = 0, 0
	wideSites = nil
	switch s.Op {
	case "sqrtPriceAtTick":
		out["sqrtPrice"] = sqrtPriceAtTick(s.Tick).String()
	case "tickAtSqrtPrice":
		out["tick"] = tickAtSqrtPrice(bi(s.SqrtPrice))
	case "amount1Delta":
		out["result"] = amount1Delta(bi(s.A), bi(s.B), bi(s.Liquidity), s.ZeroForOne).String()
	case "amount0Delta":
		out["result"] = amount0Delta(bi(s.A), bi(s.B), bi(s.Liquidity), s.ZeroForOne).String()
	case "swapStep":
		nx, ai, ao, fe := computeSwapStep(bi(s.A), bi(s.B), bi(s.Liquidity), bi(s.Amount), s.Tick)
		out["result"] = nx.String() + "," + ai.String() + "," + ao.String() + "," + fe.String()
	case "mulDiv":
		out["result"] = mulDiv(bi(s.A), bi(s.B), bi(s.D)).String()
	case "donate": // Pool.sol:466-480
		liq := bi(s.Liquidity)
		if liq.Sign() == 0 {
			rv("NoLiquidityToReceiveFees")
		}
		a0, a1 := bi(s.Amount0), bi(s.Amount1)
		d0 := new(big.Int).Neg(toInt128(a0))
		d1 := new(big.Int).Neg(toInt128(a1))
		fg0, fg1 := bi(s.Fg0), bi(s.Fg1)
		if a0.Sign() > 0 {
			fg0 = add(fg0, div(mul(a0, Q128), liq))
		}
		if a1.Sign() > 0 {
			fg1 = add(fg1, div(mul(a1, Q128), liq))
			if faultDonate {
				fg1 = add(fg1, one)
			}
		}
		out["delta"] = packDelta(d0, d1)
		out["fg0"] = fmt.Sprintf("0x%064x", fg0)
		out["fg1"] = fmt.Sprintf("0x%064x", fg1)
	case "modify": // new position in a pool; Pool.sol modifyLiquidity amounts for the three price cases
		slot0 := bi(s.Slot0)
		sp := new(big.Int).And(slot0, M160)
		tick := signed24(shr(slot0, 160))
		L := bi(s.LiqDelta)
		a, b := sqrtPriceAtTick(s.TickLower), sqrtPriceAtTick(s.TickUpper)
		var d0, d1 *big.Int
		neg := func(x *big.Int) *big.Int { return new(big.Int).Neg(u256ToInt256(x)) }
		if tick < s.TickLower {
			d0, d1 = neg(amount0Delta(a, b, L, true)), big.NewInt(0)
		} else if tick < s.TickUpper {
			d0, d1 = neg(amount0Delta(sp, b, L, true)), neg(amount1Delta(a, sp, L, true))
		} else {
			d0, d1 = big.NewInt(0), neg(amount1Delta(a, b, L, true))
		}
		out["delta"] = packDelta(toInt128(d0), toInt128(d1))
	case "swap": // Pool.sol:279-463
		slot0 := bi(s.Slot0)
		sp := new(big.Int).And(slot0, M160)
		tick := signed24(shr(slot0, 160))
		protoAll := new(big.Int).And(shr(slot0, 184), big.NewInt(0xffffff)).Int64()
		lpFee := new(big.Int).And(shr(slot0, 208), big.NewInt(0xffffff)).Int64()
		var protocolFee int64
		if s.ZeroForOne {
			protocolFee = protoAll & 0xfff
		} else {
			protocolFee = protoAll >> 12
		}
		swapFee := lpFee
		if protocolFee != 0 {
			swapFee = protocolFee + lpFee - protocolFee*lpFee/1000000
		}
		amountSpecified := bi(s.Amount)
		if swapFee >= 1000000 && amountSpecified.Sign() > 0 {
			rv("InvalidFeeForExactOut")
		}
		limit := bi(s.Limit)
		if s.ZeroForOne {
			if limit.Cmp(sp) >= 0 {
				rv("PriceLimitAlreadyExceeded")
			}
			if limit.Cmp(MINSP) <= 0 {
				rv("PriceLimitOutOfBounds")
			}
		} else {
			if limit.Cmp(sp) <= 0 {
				rv("PriceLimitAlreadyExceeded")
			}
			if limit.Cmp(MAXSP) >= 0 {
				rv("PriceLimitOutOfBounds")
			}
		}
		liq := bi(s.Liquidity)
		fg := bi(s.Fg0)
		if !s.ZeroForOne {
			fg = bi(s.Fg1)
		}
		remaining := n(amountSpecified)
		calculated := big.NewInt(0)
		toProtocol := big.NewInt(0)
		steps := 0
		for !(remaining.Sign() == 0 || sp.Cmp(limit) == 0) {
			steps++
			start := n(sp)
			tickNext, initialized := nextInit(s.Bitmap, tick, s.TickSpacing, s.ZeroForOne)
			if tickNext <= -887272 {
				tickNext = -887272
			}
			if tickNext >= 887272 {
				tickNext = 887272
			}
			spNext := sqrtPriceAtTick(tickNext)
			target := n(spNext)
			if s.ZeroForOne {
				if limit.Cmp(target) > 0 {
					target = n(limit)
				}
			} else if limit.Cmp(target) < 0 {
				target = n(limit)
			}
			var ain, aout, fee *big.Int
			sp, ain, aout, fee = computeSwapStep(sp, target, liq, remaining, swapFee)
			if amountSpecified.Sign() > 0 {
				remaining = new(big.Int).Sub(remaining, u256ToInt256(aout))
				calculated = new(big.Int).Sub(calculated, u256ToInt256(add(ain, fee)))
			} else {
				remaining = new(big.Int).Add(remaining, u256ToInt256(add(ain, fee)))
				calculated = new(big.Int).Add(calculated, u256ToInt256(aout))
			}
			if protocolFee > 0 {
				var d *big.Int
				if swapFee == protocolFee {
					d = n(fee)
				} else {
					d = div(mul(add(ain, fee), big.NewInt(protocolFee)), big.NewInt(1000000))
				}
				fee = sub(fee, d)
				toProtocol = add(toProtocol, d)
			}
			if liq.Sign() > 0 {
				fg = add(fg, div(mul(fee, Q128), liq))
			}
			if sp.Cmp(spNext) == 0 {
				if initialized {
					ti, ok := s.Ticks[fmt.Sprint(tickNext)]
					if !ok {
						panic(fmt.Sprintf("scenario lacks tick %d", tickNext))
					}
					net := bi(ti.Net)
					if s.ZeroForOne {
						net = new(big.Int).Neg(net)
					}
					liq = new(big.Int).Add(liq, net)
					if liq.Sign() < 0 || liq.Cmp(Q128) >= 0 {
						rv("SafeCastOverflow liquidity")
					}
				}
				if s.ZeroForOne {
					tick = tickNext - 1
				} else {
					tick = tickNext
				}
			} else if sp.Cmp(start) != 0 {
				tick = tickAtSqrtPrice(sp)
			}
		}
		m24 := big.NewInt(0xffffff)
		newSlot0 := new(big.Int).AndNot(slot0, new(big.Int).Sub(new(big.Int).Lsh(one, 184), one))
		newSlot0.Or(newSlot0, sp)
		newSlot0.Or(newSlot0, new(big.Int).Lsh(new(big.Int).And(big.NewInt(tick), m24), 160))
		used := new(big.Int).Sub(amountSpecified, remaining)
		var d0, d1 *big.Int
		if s.ZeroForOne != (amountSpecified.Sign() < 0) {
			d0, d1 = toInt128(calculated), toInt128(used)
		} else {
			d0, d1 = toInt128(used), toInt128(calculated)
		}
		out["delta"] = packDelta(d0, d1)
		out["slot0"] = fmt.Sprintf("0x%064x", newSlot0)
		out["liquidity"] = fmt.Sprintf("0x%064x", liq)
		if s.ZeroForOne {
			out["fg0"] = fmt.Sprintf("0x%064x", fg)
			out["fg1"] = fmt.Sprintf("0x%064x", bi(s.Fg1))
		} else {
			out["fg0"] = fmt.Sprintf("0x%064x", bi(s.Fg0))
			out["fg1"] = fmt.Sprintf("0x%064x", fg)
		}
		out["toProtocol"] = toProtocol.String()
		out["steps"] = steps
	default:
		panic("unknown op " + s.Op)
	}
	out["wideMulDiv"] = wideCount
	out["narrowMulDiv"] = narrowCount
	out["wideSites"] = wideSites
	return out
}

func signed24(x *big.Int) int64 {
	v := new(big.Int).And(x, big.NewInt(0xffffff)).Int64()
	if v >= 1<<23 {
		v -= 1 << 24
	}
	return v
}

func main() {
	var scs []Scenario
	if err := json.NewDecoder(os.Stdin).Decode(&scs); err != nil {
		panic(err)
	}
	res := make([]map[string]interface{}, 0, len(scs))
	for _, s := range scs {
		res = append(res, run(s))
	}
	json.NewEncoder(os.Stdout).Encode(res)
}
