// Independent model of the pool math of this repository's src/, written by the cycle 40 verifier
// from the Solidity text. It shares no code with tools/opdiff. Integers are math/big, wrapped to
// 256 bits where the source is unchecked or assembly.
package main

import (
	"errors"
	"fmt"
	"math/big"
)

var (
	one    = big.NewInt(1)
	zero   = big.NewInt(0)
	two256 = new(big.Int).Lsh(one, 256)
	maxU   = new(big.Int).Sub(two256, one)
	q96    = new(big.Int).Lsh(one, 96)
	q128   = new(big.Int).Lsh(one, 128)
	mask160 = new(big.Int).Sub(new(big.Int).Lsh(one, 160), one)
	int128max = new(big.Int).Sub(new(big.Int).Lsh(one, 127), one)
	int255max = new(big.Int).Sub(new(big.Int).Lsh(one, 255), one)
	minSqrt, _ = new(big.Int).SetString("4295128739", 10)
	maxSqrt, _ = new(big.Int).SetString("1461446703485210103287273052203988822378723970342", 10)
)

var errRevert = errors.New("revert")

type revertErr struct{ why string }

func (r revertErr) Error() string { return "revert: " + r.why }
func rev(s string)                { panic(revertErr{s}) }

func w(x *big.Int) *big.Int { return new(big.Int).And(x, maxU) } // wrap to 256 bits (handles negatives)
func add(a, b *big.Int) *big.Int { return w(new(big.Int).Add(a, b)) }
func sub(a, b *big.Int) *big.Int { return w(new(big.Int).Sub(a, b)) }
func mul(a, b *big.Int) *big.Int { return w(new(big.Int).Mul(a, b)) }
func div(a, b *big.Int) *big.Int {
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
func b2i(b bool) *big.Int {
	if b {
		return big.NewInt(1)
	}
	return big.NewInt(0)
}

// ---- MULMOD with a fault hook -------------------------------------------------------------
// Every MULMOD the source writes goes through here with a label naming the source site.
type mmRec struct {
	Site       string
	A, B, M, R *big.Int
	Wide       bool
}

var mmLog []mmRec
var mmFault func(idx int, rec *mmRec) *big.Int // returns replacement or nil
var mmRecord = true

func mulmod(a, b, m *big.Int, site string) *big.Int {
	var r *big.Int
	p := new(big.Int).Mul(a, b)
	if m.Sign() == 0 {
		r = big.NewInt(0)
	} else {
		r = new(big.Int).Rem(p, m)
	}
	rec := mmRec{site, a, b, m, r, p.Cmp(two256) >= 0}
	if mmFault != nil {
		if f := mmFault(len(mmLog), &rec); f != nil {
			r = f
			rec.R = f
		}
	}
	if mmRecord {
		mmLog = append(mmLog, rec)
	}
	return r
}

// FullMath.mulDiv, src/libraries/FullMath.sol:14-102, operation by operation.
func mulDiv(a, b, den *big.Int, site string) *big.Int {
	prod0 := mul(a, b)
	mm := mulmod(a, b, maxU, site+"/mulDiv.mm(not0)")
	prod1 := sub(sub(mm, prod0), b2i(mm.Cmp(prod0) < 0))
	if !(den.Cmp(prod1) > 0) {
		rev("mulDiv require(denominator > prod1) " + site)
	}
	if prod1.Sign() == 0 {
		return div(prod0, den)
	}
	remainder := mulmod(a, b, den, site+"/mulDiv.rem(den)")
	prod1 = sub(prod1, b2i(remainder.Cmp(prod0) > 0))
	prod0 = sub(prod0, remainder)
	twos := new(big.Int).And(sub(zero, den), den)
	den = div(den, twos)
	prod0 = div(prod0, twos)
	twos = add(div(sub(zero, twos), twos), one)
	prod0 = new(big.Int).Or(prod0, mul(prod1, twos))
	inv := new(big.Int).Xor(mul(big.NewInt(3), den), big.NewInt(2))
	for i := 0; i < 6; i++ {
		inv = mul(inv, sub(big.NewInt(2), mul(den, inv)))
	}
	return mul(prod0, inv)
}

// FullMath.mulDivRoundingUp, FullMath.sol:109-116
func mulDivRoundingUp(a, b, den *big.Int, site string) *big.Int {
	r := mulDiv(a, b, den, site)
	if mulmod(a, b, den, site+"/roundUp.mulmod").Sign() != 0 {
		r = add(r, one)
		if !(r.Sign() > 0) {
			rev("mulDivRoundingUp overflow")
		}
	}
	return r
}

func divRoundingUp(x, y *big.Int) *big.Int { return add(div(x, y), b2i(mod(x, y).Sign() > 0)) }
func simpleMulDiv(a, b, d *big.Int) *big.Int { return div(mul(a, b), d) }

// ---- TickMath -----------------------------------------------------------------------------
var tickConsts = []string{
	"fff97272373d413259a46990580e213a", "fff2e50f5f656932ef12357cf3c7fdcc", "ffe5caca7e10e4e61c3624eaa0941cd0",
	"ffcb9843d60f6159c9db58835c926644", "ff973b41fa98c081472e6896dfb254c0", "ff2ea16466c96a3843ec78b326b52861",
	"fe5dee046a99a2a811c461f1969c3053", "fcbe86c7900a88aedcffc83b479aa3a4", "f987a7253ac413176f2b074cf7815e54",
	"f3392b0822b70005940c7a398e4b70f3", "e7159475a2c29b7443b29c7fa6e889d9", "d097f3bdfd2022b8845ad8f792aa5825",
	"a9f746462d870fdf8a65dc1f90e061e5", "70d869a156d2a1b890bb3df62baf32f7", "31be135f97d08fd981231505542fcfa6",
	"9aa508b5b7a84e1c677de54f3e99bc9", "5d6af8dedb81196699c329225ee604", "2216e584f5fa1ea926041bedfe98",
	"48a170391f7dc42444e8fa2",
}

func hexi(s string) *big.Int { v, ok := new(big.Int).SetString(s, 16); if !ok { panic(s) }; return v }

const MAX_TICK = 887272
const MIN_TICK = -887272

func getSqrtPriceAtTick(tick int) *big.Int {
	abs := tick
	if abs < 0 {
		abs = -abs
	}
	if abs > MAX_TICK {
		rev("InvalidTick")
	}
	var price *big.Int
	if abs&1 != 0 {
		price = hexi("fffcb933bd6fad37aa2d162d1a594001")
	} else {
		price = new(big.Int).Set(q128)
	}
	for i, c := range tickConsts {
		if abs&(2<<uint(i)) != 0 {
			price = new(big.Int).Rsh(mul(price, hexi(c)), 128)
		}
	}
	if tick > 0 {
		price = div(maxU, price)
	}
	return new(big.Int).Rsh(add(price, big.NewInt(0xffffffff)), 32)
}

// signed helpers on 256 bit words
func toSigned(x *big.Int) *big.Int {
	if x.Bit(255) == 1 {
		return new(big.Int).Sub(x, two256)
	}
	return new(big.Int).Set(x)
}

func getTickAtSqrtPrice(sp *big.Int) int {
	if sp.Cmp(minSqrt) < 0 || sp.Cmp(maxSqrt) >= 0 {
		rev("InvalidSqrtPrice")
	}
	price := new(big.Int).Lsh(sp, 32)
	msb := price.BitLen() - 1
	var r *big.Int
	if msb >= 128 {
		r = new(big.Int).Rsh(price, uint(msb-127))
	} else {
		r = new(big.Int).Lsh(price, uint(127-msb))
	}
	log2 := new(big.Int).Lsh(big.NewInt(int64(msb-128)), 64) // signed, unbounded
	for i := 63; i >= 50; i-- {
		r = new(big.Int).Rsh(mul(r, r), 127)
		f := new(big.Int).Rsh(r, 128)
		log2 = new(big.Int).Or(log2, new(big.Int).Lsh(f, uint(i))) // big.Int Or is two's complement for negatives
		if i > 50 {
			r = new(big.Int).Rsh(r, uint(f.Uint64()))
		}
	}
	k, _ := new(big.Int).SetString("255738958999603826347141", 10)
	ls := new(big.Int).Mul(log2, k)
	lo, _ := new(big.Int).SetString("3402992956809132418596140100660247210", 10)
	hi, _ := new(big.Int).SetString("291339464771989622907027621153398088495", 10)
	tickLow := int(new(big.Int).Rsh(new(big.Int).Sub(ls, lo), 128).Int64()) // Rsh on negative big.Int is arithmetic
	tickHi := int(new(big.Int).Rsh(new(big.Int).Add(ls, hi), 128).Int64())
	if tickLow == tickHi {
		return tickLow
	}
	if getSqrtPriceAtTick(tickHi).Cmp(sp) <= 0 {
		return tickHi
	}
	return tickLow
}

// ---- SqrtPriceMath ------------------------------------------------------------------------
func toUint160(x *big.Int) *big.Int {
	if x.Cmp(mask160) > 0 {
		rev("SafeCast toUint160")
	}
	return x
}

func nextFromAmount0RoundingUp(sp, liq, amount *big.Int, addf bool) *big.Int {
	if amount.Sign() == 0 {
		return sp
	}
	n1 := new(big.Int).Lsh(liq, 96)
	if addf {
		product := mul(amount, sp)
		if div(product, amount).Cmp(sp) == 0 {
			den := add(n1, product)
			if den.Cmp(n1) >= 0 {
				return new(big.Int).And(mulDivRoundingUp(n1, sp, den, "next0.add"), mask160)
			}
		}
		// checked add
		d := new(big.Int).Add(div(n1, sp), amount)
		if d.Cmp(maxU) > 0 {
			rev("panic overflow")
		}
		return new(big.Int).And(divRoundingUp(n1, d), mask160)
	}
	product := mul(amount, sp)
	if !(div(product, amount).Cmp(sp) == 0 && n1.Cmp(product) > 0) {
		rev("PriceOverflow")
	}
	den := sub(n1, product)
	return toUint160(mulDivRoundingUp(n1, sp, den, "next0.sub"))
}

func nextFromAmount1RoundingDown(sp, liq, amount *big.Int, addf bool) *big.Int {
	if addf {
		var q *big.Int
		if amount.Cmp(mask160) <= 0 {
			if liq.Sign() == 0 {
				rev("panic div0")
			}
			q = div(new(big.Int).Lsh(amount, 96), liq)
		} else {
			q = mulDiv(amount, q96, liq, "next1.add")
		}
		s := new(big.Int).Add(sp, q)
		if s.Cmp(maxU) > 0 {
			rev("panic overflow")
		}
		return toUint160(s)
	}
	var q *big.Int
	if amount.Cmp(mask160) <= 0 {
		q = divRoundingUp(new(big.Int).Lsh(amount, 96), liq)
	} else {
		q = mulDivRoundingUp(amount, q96, liq, "next1.sub")
	}
	if !(sp.Cmp(q) > 0) {
		rev("NotEnoughLiquidity")
	}
	return sub(sp, q)
}

func nextFromInput(sp, liq, amt *big.Int, zfo bool) *big.Int {
	if sp.Sign() == 0 || liq.Sign() == 0 {
		rev("InvalidPriceOrLiquidity")
	}
	if zfo {
		return nextFromAmount0RoundingUp(sp, liq, amt, true)
	}
	return nextFromAmount1RoundingDown(sp, liq, amt, true)
}
func nextFromOutput(sp, liq, amt *big.Int, zfo bool) *big.Int {
	if sp.Sign() == 0 || liq.Sign() == 0 {
		rev("InvalidPriceOrLiquidity")
	}
	if zfo {
		return nextFromAmount1RoundingDown(sp, liq, amt, false)
	}
	return nextFromAmount0RoundingUp(sp, liq, amt, false)
}

func getAmount0Delta(a, b, liq *big.Int, roundUp bool) *big.Int {
	if a.Cmp(b) > 0 {
		a, b = b, a
	}
	if a.Sign() == 0 {
		rev("InvalidPrice")
	}
	n1 := new(big.Int).Lsh(liq, 96)
	n2 := sub(b, a)
	if roundUp {
		return divRoundingUp(mulDivRoundingUp(n1, n2, b, "amt0.up"), a)
	}
	return div(mulDiv(n1, n2, b, "amt0.down"), a)
}

// SqrtPriceMath.getAmount1Delta, SqrtPriceMath.sol:234-254. Site B is the call below when wide.
func getAmount1Delta(a, b, liq *big.Int, roundUp bool) *big.Int {
	num := new(big.Int).Abs(new(big.Int).Sub(a, b))
	amount1 := mulDiv(liq, num, q96, "amt1")
	mm := mulmod(liq, num, q96, "amt1/line252.mulmod(Q96)")
	r := add(amount1, b2i(mm.Sign() > 0 && roundUp))
	if amt1WordFault != nil && new(big.Int).Mul(liq, num).Cmp(two256) >= 0 {
		if f := amt1WordFault(r); f != nil {
			return f
		}
	}
	return r
}

// word level fault: replaces the value getAmount1Delta returns when its product is wide
var amt1WordFault func(r *big.Int) *big.Int

// ---- SwapMath.computeSwapStep, SwapMath.sol:51-107 ----------------------------------------
var million = big.NewInt(1000000)

func computeSwapStep(cur, target, liq, amountRemaining *big.Int, feePips int64) (next, amountIn, amountOut, feeAmount *big.Int, branch string) {
	fee := big.NewInt(feePips)
	zfo := cur.Cmp(target) >= 0
	exactIn := amountRemaining.Sign() < 0
	if exactIn {
		absRem := new(big.Int).Neg(amountRemaining)
		less := mulDiv(absRem, new(big.Int).Sub(million, fee), million, "step.lessFee")
		if zfo {
			amountIn = getAmount0Delta(target, cur, liq, true)
		} else {
			amountIn = getAmount1Delta(cur, target, liq, true)
		}
		if less.Cmp(amountIn) >= 0 {
			branch = "exactIn:reached-target"
			next = target
			if fee.Cmp(million) == 0 {
				feeAmount = amountIn
			} else {
				feeAmount = mulDivRoundingUp(amountIn, fee, new(big.Int).Sub(million, fee), "step.fee")
			}
		} else {
			branch = "exactIn:exhausted"
			amountIn = less
			next = nextFromInput(cur, liq, less, zfo)
			feeAmount = sub(absRem, amountIn)
		}
		if zfo {
			amountOut = getAmount1Delta(next, cur, liq, false)
		} else {
			amountOut = getAmount0Delta(cur, next, liq, false)
		}
	} else {
		if zfo {
			amountOut = getAmount1Delta(target, cur, liq, false)
		} else {
			amountOut = getAmount0Delta(cur, target, liq, false)
		}
		if amountRemaining.Cmp(amountOut) >= 0 {
			branch = "exactOut:reached-target"
			next = target
		} else {
			branch = "exactOut:capped"
			amountOut = new(big.Int).Set(amountRemaining)
			next = nextFromOutput(cur, liq, amountOut, zfo)
		}
		if zfo {
			amountIn = getAmount0Delta(next, cur, liq, true)
		} else {
			amountIn = getAmount1Delta(cur, next, liq, true)
		}
		feeAmount = mulDivRoundingUp(amountIn, fee, new(big.Int).Sub(million, fee), "step.fee")
	}
	return
}

// ---- Pool ---------------------------------------------------------------------------------
type TickInfo struct {
	Gross, Net   *big.Int
	Out0, Out1   *big.Int
}
type Pool struct {
	SqrtP    *big.Int
	Tick     int
	LpFee    int64
	Fg0, Fg1 *big.Int
	Liq      *big.Int
	Ticks    map[int]*TickInfo
	Bitmap   map[int]*big.Int // wordPos -> word
	Spacing  int
	// one position
	PosLiq, PosIn0, PosIn1 *big.Int
}

func newPool(spacing int, fee int64) *Pool {
	return &Pool{SqrtP: big.NewInt(0), Fg0: big.NewInt(0), Fg1: big.NewInt(0), Liq: big.NewInt(0), Ticks: map[int]*TickInfo{}, Bitmap: map[int]*big.Int{}, Spacing: spacing, LpFee: fee,
		PosLiq: big.NewInt(0), PosIn0: big.NewInt(0), PosIn1: big.NewInt(0)}
}

func (p *Pool) initialize(sp *big.Int) {
	if p.SqrtP.Sign() != 0 {
		rev("PoolAlreadyInitialized")
	}
	p.Tick = getTickAtSqrtPrice(sp)
	p.SqrtP = new(big.Int).Set(sp)
}

func floorDiv(a, b int) int { // compress: sdiv then minus one when the signed remainder is negative
	q := a / b
	if a%b < 0 {
		q--
	}
	return q
}
func (p *Pool) word(pos int) *big.Int {
	if v, ok := p.Bitmap[pos]; ok {
		return v
	}
	return big.NewInt(0)
}
func (p *Pool) flipTick(tick int) {
	if tick%p.Spacing != 0 {
		rev("TickMisaligned")
	}
	c := tick / p.Spacing
	wp := c >> 8 // Go >> on negative int is arithmetic
	bit := uint(c & 0xff)
	p.Bitmap[wp] = new(big.Int).Xor(p.word(wp), new(big.Int).Lsh(one, bit))
}
func (p *Pool) nextInitialized(tick int, lte bool) (int, bool) {
	c := floorDiv(tick, p.Spacing)
	if lte {
		wp := c >> 8
		bit := uint(c & 0xff)
		mask := new(big.Int).Rsh(maxU, 255-bit)
		masked := new(big.Int).And(p.word(wp), mask)
		if masked.Sign() != 0 {
			return (c - int(bit-uint(masked.BitLen()-1))) * p.Spacing, true
		}
		return (c - int(bit)) * p.Spacing, false
	}
	c++
	wp := c >> 8
	bit := uint(c & 0xff)
	mask := w(new(big.Int).Not(new(big.Int).Sub(new(big.Int).Lsh(one, bit), one)))
	masked := new(big.Int).And(p.word(wp), mask)
	if masked.Sign() != 0 {
		lsb := masked.TrailingZeroBits()
		return (c + int(lsb-bit)) * p.Spacing, true
	}
	return (c + int(255-bit)) * p.Spacing, false
}

func toInt128(x *big.Int, what string) *big.Int { // x is a signed unbounded integer
	if x.Cmp(int128max) > 0 || x.Cmp(new(big.Int).Neg(new(big.Int).Lsh(one, 127))) < 0 {
		rev("SafeCast toInt128 " + what)
	}
	return x
}
func toInt256(x *big.Int, what string) *big.Int { // uint256 -> int256
	if x.Cmp(int255max) > 0 {
		rev("SafeCast toInt256 " + what)
	}
	return x
}
func addDelta(x, y *big.Int) *big.Int {
	z := new(big.Int).Add(x, y)
	if z.Sign() < 0 || z.BitLen() > 128 {
		rev("SafeCastOverflow addDelta")
	}
	return z
}

func (p *Pool) tick(t int) *TickInfo {
	if v, ok := p.Ticks[t]; ok {
		return v
	}
	v := &TickInfo{big.NewInt(0), big.NewInt(0), big.NewInt(0), big.NewInt(0)}
	p.Ticks[t] = v
	return v
}

func (p *Pool) updateTick(t int, d *big.Int, upper bool) (bool, *big.Int) {
	info := p.tick(t)
	before := info.Gross
	after := addDelta(before, d)
	flipped := (after.Sign() == 0) != (before.Sign() == 0)
	if before.Sign() == 0 && t <= p.Tick {
		info.Out0 = new(big.Int).Set(p.Fg0)
		info.Out1 = new(big.Int).Set(p.Fg1)
	}
	if upper {
		info.Net = new(big.Int).Sub(info.Net, d)
	} else {
		info.Net = new(big.Int).Add(info.Net, d)
	}
	info.Gross = after
	return flipped, after
}

func (p *Pool) maxLiqPerTick() *big.Int {
	minT := floorDiv(MIN_TICK, p.Spacing)
	maxT := MAX_TICK / p.Spacing
	return div(new(big.Int).Sub(q128, one), big.NewInt(int64(maxT-minT+1)))
}

func (p *Pool) feeGrowthInside(lo, hi int) (*big.Int, *big.Int) {
	l, u := p.tick(lo), p.tick(hi)
	if p.Tick < lo {
		return sub(l.Out0, u.Out0), sub(l.Out1, u.Out1)
	} else if p.Tick >= hi {
		return sub(u.Out0, l.Out0), sub(u.Out1, l.Out1)
	}
	return sub(sub(p.Fg0, l.Out0), u.Out0), sub(sub(p.Fg1, l.Out1), u.Out1)
}

// modifyLiquidity for the single position of the model. Returns (delta0, delta1, fees0, fees1), signed.
func (p *Pool) modifyLiquidity(lo, hi int, d *big.Int) (d0, d1, f0, f1 *big.Int) {
	if lo >= hi || lo < MIN_TICK || hi > MAX_TICK {
		rev("ticks")
	}
	if d.Sign() != 0 {
		fl, gl := p.updateTick(lo, d, false)
		fu, gu := p.updateTick(hi, d, true)
		if d.Sign() >= 0 {
			m := p.maxLiqPerTick()
			if gl.Cmp(m) > 0 || gu.Cmp(m) > 0 {
				rev("TickLiquidityOverflow")
			}
		}
		if fl {
			p.flipTick(lo)
		}
		if fu {
			p.flipTick(hi)
		}
	}
	in0, in1 := p.feeGrowthInside(lo, hi)
	liq := p.PosLiq
	if d.Sign() == 0 {
		if liq.Sign() == 0 {
			rev("CannotUpdateEmptyPosition")
		}
	} else {
		p.PosLiq = addDelta(liq, d)
	}
	f0 = toInt128(mulDiv(sub(in0, p.PosIn0), liq, q128, "pos.fee0"), "fees0")
	f1 = toInt128(mulDiv(sub(in1, p.PosIn1), liq, q128, "pos.fee1"), "fees1")
	p.PosIn0, p.PosIn1 = in0, in1
	d0, d1 = big.NewInt(0), big.NewInt(0)
	amt := func(fn func(a, b, l *big.Int, up bool) *big.Int, a, b *big.Int, what string) *big.Int {
		if d.Sign() < 0 {
			return toInt128(toInt256(fn(a, b, new(big.Int).Neg(d), false), what), what)
		}
		return toInt128(new(big.Int).Neg(toInt256(fn(a, b, d, true), what)), what)
	}
	if d.Sign() != 0 {
		if p.Tick < lo {
			d0 = amt(getAmount0Delta, getSqrtPriceAtTick(lo), getSqrtPriceAtTick(hi), "ml.amount0")
		} else if p.Tick < hi {
			d0 = amt(getAmount0Delta, p.SqrtP, getSqrtPriceAtTick(hi), "ml.amount0")
			d1 = amt(getAmount1Delta, getSqrtPriceAtTick(lo), p.SqrtP, "ml.amount1")
			p.Liq = addDelta(p.Liq, d)
		} else {
			d1 = amt(getAmount1Delta, getSqrtPriceAtTick(lo), getSqrtPriceAtTick(hi), "ml.amount1")
		}
	}
	return
}

type StepTrace struct {
	Start, Target, Next       string
	TickNext                  int
	Initialized               bool
	Liq                       string
	AmountIn, AmountOut, Fee  string
	Branch                    string
}

// Pool.swap, Pool.sol:279-463, protocol fee zero.
func (p *Pool) swap(amountSpecified *big.Int, zfo bool, limit *big.Int) (d0, d1 *big.Int, steps []StepTrace) {
	if amountSpecified.Sign() == 0 {
		return big.NewInt(0), big.NewInt(0), nil
	}
	if zfo {
		if limit.Cmp(p.SqrtP) >= 0 {
			rev("PriceLimitAlreadyExceeded")
		}
		if limit.Cmp(minSqrt) <= 0 {
			rev("PriceLimitOutOfBounds")
		}
	} else {
		if limit.Cmp(p.SqrtP) <= 0 {
			rev("PriceLimitAlreadyExceeded")
		}
		if limit.Cmp(maxSqrt) >= 0 {
			rev("PriceLimitOutOfBounds")
		}
	}
	rem := new(big.Int).Set(amountSpecified)
	calc := big.NewInt(0)
	sp := new(big.Int).Set(p.SqrtP)
	tick := p.Tick
	liq := new(big.Int).Set(p.Liq)
	var fg *big.Int
	if zfo {
		fg = new(big.Int).Set(p.Fg0)
	} else {
		fg = new(big.Int).Set(p.Fg1)
	}
	for !(rem.Sign() == 0 || sp.Cmp(limit) == 0) {
		start := sp
		tn, init := p.nextInitialized(tick, zfo)
		if tn <= MIN_TICK {
			tn = MIN_TICK
		}
		if tn >= MAX_TICK {
			tn = MAX_TICK
		}
		spNext := getSqrtPriceAtTick(tn)
		// getSqrtPriceTarget
		target := spNext
		if zfo {
			if limit.Cmp(spNext) > 0 {
				target = limit
			}
		} else {
			if limit.Cmp(spNext) < 0 {
				target = limit
			}
		}
		nsp, ain, aout, fee, br := computeSwapStep(sp, target, liq, rem, p.LpFee)
		steps = append(steps, StepTrace{start.String(), target.String(), nsp.String(), tn, init, liq.String(), ain.String(), aout.String(), fee.String(), br})
		sp = nsp
		if amountSpecified.Sign() > 0 {
			rem = new(big.Int).Sub(rem, toInt256(aout, "step.amountOut"))
			sum := new(big.Int).Add(ain, fee) // checked add, Pool.sol:375 is outside the unchecked block
			if sum.Cmp(maxU) > 0 {
				rev("panic uint256 overflow in+fee")
			}
			calc = new(big.Int).Sub(calc, toInt256(sum, "step.in+fee"))
		} else {
			rem = new(big.Int).Add(rem, toInt256(add(ain, fee), "step.in+fee"))
			calc = new(big.Int).Add(calc, toInt256(aout, "step.amountOut"))
		}
		// checked int256 arithmetic on calc
		if calc.Cmp(int255max) > 0 || calc.Cmp(new(big.Int).Neg(new(big.Int).Lsh(one, 255))) < 0 {
			rev("panic int256 overflow")
		}
		if liq.Sign() > 0 {
			fg = add(fg, simpleMulDiv(fee, q128, liq))
		}
		if sp.Cmp(spNext) == 0 {
			if init {
				info := p.tick(tn)
				var g0, g1 *big.Int
				if zfo {
					g0, g1 = fg, p.Fg1
				} else {
					g0, g1 = p.Fg0, fg
				}
				info.Out0 = sub(g0, info.Out0)
				info.Out1 = sub(g1, info.Out1)
				net := info.Net
				if zfo {
					net = new(big.Int).Neg(net)
				}
				liq = addDelta(liq, net)
			}
			if zfo {
				tick = tn - 1
			} else {
				tick = tn
			}
		} else if sp.Cmp(start) != 0 {
			tick = getTickAtSqrtPrice(sp)
		}
	}
	p.SqrtP, p.Tick, p.Liq = sp, tick, liq
	if zfo {
		p.Fg0 = fg
	} else {
		p.Fg1 = fg
	}
	spec := new(big.Int).Sub(amountSpecified, rem)
	if zfo != (amountSpecified.Sign() < 0) {
		d0, d1 = toInt128(calc, "swapDelta.calc"), toInt128(spec, "swapDelta.spec")
	} else {
		d0, d1 = toInt128(spec, "swapDelta.spec"), toInt128(calc, "swapDelta.calc")
	}
	return
}

func (p *Pool) donate(a0, a1 *big.Int) (d0, d1 *big.Int) {
	if p.Liq.Sign() == 0 {
		rev("NoLiquidityToReceiveFees")
	}
	d0 = new(big.Int).Neg(toInt128(a0, "donate0"))
	d1 = new(big.Int).Neg(toInt128(a1, "donate1"))
	if a0.Sign() > 0 {
		p.Fg0 = add(p.Fg0, simpleMulDiv(a0, q128, p.Liq))
	}
	if a1.Sign() > 0 {
		p.Fg1 = add(p.Fg1, simpleMulDiv(a1, q128, p.Liq))
	}
	return
}

func (p *Pool) slot0Word() *big.Int { // Slot0.sol layout: lpFee<<208 | protocolFee<<184 | tick(24)<<160 | sqrtPrice
	t := new(big.Int).And(w(big.NewInt(int64(p.Tick))), big.NewInt(0xffffff))
	x := new(big.Int).Lsh(big.NewInt(p.LpFee), 208)
	x.Or(x, new(big.Int).Lsh(t, 160))
	x.Or(x, p.SqrtP)
	return x
}

func h(x *big.Int) string { return fmt.Sprintf("0x%064x", w(x)) }
