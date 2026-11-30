package main

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"math/big"
	"math/rand"
	"os"
)

type Step struct {
	Name    string            `json:"name"`
	Revert  string            `json:"revert,omitempty"`
	Delta0  string            `json:"delta0"`
	Delta1  string            `json:"delta1"`
	Slot0   string            `json:"slot0Word"`
	SqrtP   string            `json:"sqrtPriceX96"`
	Tick    int               `json:"tick"`
	Liq     string            `json:"liquidity"`
	Fg0     string            `json:"feeGrowthGlobal0X128"`
	Fg1     string            `json:"feeGrowthGlobal1X128"`
	Steps   []StepTrace       `json:"swapSteps,omitempty"`
	Extra   map[string]string `json:"extra,omitempty"`
}

func bi(s string) *big.Int { v, ok := new(big.Int).SetString(s, 10); if !ok { panic(s) }; return v }

func snap(p *Pool, name string, d0, d1 *big.Int, st []StepTrace) Step {
	return Step{Name: name, Delta0: d0.String(), Delta1: d1.String(), Slot0: h(p.slot0Word()), SqrtP: p.SqrtP.String(), Tick: p.Tick,
		Liq: p.Liq.String(), Fg0: p.Fg0.String(), Fg1: p.Fg1.String(), Steps: st}
}

// runCanary runs the sequence of cleared[12]. swapIn and outAmt are parameters so the bound can be explored.
func runCanary(swapIn, outAmt *big.Int, limitUp, limitDown *big.Int) (out []Step) {
	defer func() {
		if r := recover(); r != nil {
			if re, ok := r.(revertErr); ok {
				out = append(out, Step{Name: "REVERT", Revert: re.why})
				return
			}
			panic(r)
		}
	}()
	L := bi("111784961187105461123044393390")
	p := newPool(32767, canaryFee)
	p.initialize(getSqrtPriceAtTick(851941))
	out = append(out, snap(p, "initialize", big.NewInt(0), big.NewInt(0), nil))
	d0, d1, f0, f1 := p.modifyLiquidity(851942, 884709, L)
	s := snap(p, "modifyLiquidity", d0, d1, nil)
	s.Extra = map[string]string{"fees0": f0.String(), "fees1": f1.String(), "sqrtAt851942": getSqrtPriceAtTick(851942).String(), "sqrtAt884709": getSqrtPriceAtTick(884709).String(),
		"maxLiquidityPerTick": p.maxLiqPerTick().String(), "bitmapWord0": h(p.word(0))}
	out = append(out, s)
	a, b, st := p.swap(new(big.Int).Neg(swapIn), false, limitUp)
	out = append(out, snap(p, "swap oneForZero exactIn", a, b, st))
	a, b = p.donate(big.NewInt(1), big.NewInt(1))
	out = append(out, snap(p, "donate(1,1)", a, b, nil))
	a, b, st = p.swap(outAmt, true, limitDown)
	out = append(out, snap(p, "swap zeroForOne exactOut", a, b, st))
	return
}

var canaryFee int64 = 3000

func digest(v interface{}) string {
	b, _ := json.Marshal(v)
	return fmt.Sprintf("%x", sha256.Sum256(b))
}

func selftest() map[string]interface{} {
	res := map[string]interface{}{}
	rng := rand.New(rand.NewSource(40))
	mmRecord = false
	// 1. mulDiv against floor division, random widths and edges
	bad, n, wide := 0, 0, 0
	rnd := func() *big.Int {
		bits := rng.Intn(257)
		if bits == 0 {
			return big.NewInt(0)
		}
		x := new(big.Int).Rand(rng, new(big.Int).Lsh(one, uint(bits)))
		switch rng.Intn(8) {
		case 0:
			return new(big.Int).Sub(new(big.Int).Lsh(one, uint(bits)), one)
		case 1:
			return new(big.Int).Lsh(one, uint(bits-1))
		}
		return x
	}
	for i := 0; i < 300000; i++ {
		a, b, d := rnd(), rnd(), rnd()
		p := new(big.Int).Mul(a, b)
		if d.Sign() == 0 {
			continue
		}
		q := new(big.Int).Quo(p, d)
		if q.Cmp(maxU) > 0 {
			continue
		}
		n++
		if p.Cmp(two256) >= 0 {
			wide++
		}
		func() {
			defer func() {
				if r := recover(); r != nil {
					bad++
				}
			}()
			if mulDiv(a, b, d, "t").Cmp(q) != 0 {
				bad++
			}
			up := new(big.Int).Set(q)
			if new(big.Int).Rem(p, d).Sign() != 0 {
				up.Add(up, one)
			}
			if up.Cmp(maxU) <= 0 && mulDivRoundingUp(a, b, d, "t").Cmp(up) != 0 {
				bad++
			}
		}()
	}
	res["mulDiv"] = map[string]int{"cases": n, "wide": wide, "mismatch": bad}
	// 2. the two constants written in TickMath.sol
	res["minSqrtMatches"] = getSqrtPriceAtTick(MIN_TICK).Cmp(minSqrt) == 0
	res["maxSqrtMatches"] = getSqrtPriceAtTick(MAX_TICK).Cmp(maxSqrt) == 0
	// 3. round trip and monotonicity on a sample of ticks plus the canary ticks
	rt, mono := 0, 0
	ticks := []int{MIN_TICK, MIN_TICK + 1, -1, 0, 1, 851941, 851942, 884709, MAX_TICK - 1}
	for i := 0; i < 20000; i++ {
		ticks = append(ticks, rng.Intn(2*MAX_TICK)-MAX_TICK)
	}
	for _, t := range ticks {
		sp := getSqrtPriceAtTick(t)
		if t < MAX_TICK && getTickAtSqrtPrice(sp) != t {
			rt++
		}
		if t > MIN_TICK && t < MAX_TICK && getTickAtSqrtPrice(new(big.Int).Sub(sp, one)) != t-1 {
			rt++
		}
		if t < MAX_TICK && getSqrtPriceAtTick(t+1).Cmp(sp) <= 0 {
			mono++
		}
	}
	res["tickRoundTrip"] = map[string]int{"ticks": len(ticks), "mismatch": rt, "notIncreasing": mono}
	mmRecord = true
	return res
}

func main() {
	out := map[string]interface{}{}
	out["selftest"] = selftest()
	up := new(big.Int).Sub(maxSqrt, one)
	down := new(big.Int).Add(minSqrt, one)

	// ---- R1: the canary -------------------------------------------------------------------
	mmLog = nil
	base := runCanary(big.NewInt(2000), big.NewInt(1000), up, down)
	out["canary"] = base
	// the MULMOD executions of the sequence, by site, and which were wide
	type mm struct{ Idx int; Site, A, B, M, R string; Wide bool }
	var mms []mm
	var wideIdx []int
	for i, r := range mmLog {
		mms = append(mms, mm{i, r.Site, r.A.String(), r.B.String(), h(r.M), r.R.String(), r.Wide})
		if r.Wide {
			wideIdx = append(wideIdx, i)
		}
	}
	out["mulmodLog"] = mms
	baseDigest := digest(base)
	out["canaryDigest"] = baseDigest
	// limit sensitivity: the same sequence with a limit of sqrt(884709) - 1 gives the same read-back values?
	lim2 := runCanary(big.NewInt(2000), big.NewInt(1000), new(big.Int).Sub(getSqrtPriceAtTick(884709), one), getSqrtPriceAtTick(851942))
	same := true
	for i := range base {
		if base[i].Slot0 != lim2[i].Slot0 || base[i].Fg0 != lim2[i].Fg0 || base[i].Fg1 != lim2[i].Fg1 || base[i].Delta0 != lim2[i].Delta0 || base[i].Delta1 != lim2[i].Delta1 {
			same = false
		}
	}
	out["readBackIndependentOfPriceLimit"] = same

	// ---- R2: faults at site B ---------------------------------------------------------------
	type fres struct {
		Fault    string `json:"fault"`
		Site     string `json:"site"`
		Changed  bool   `json:"readBackChanged"`
		Reverted string `json:"reverted,omitempty"`
		FirstDiff string `json:"firstDifference,omitempty"`
	}
	var fr []fres
	cmp := func(x []Step) (bool, string, string) {
		for i := range x {
			if x[i].Name == "REVERT" {
				return true, x[i].Revert, "revert at step " + fmt.Sprint(i)
			}
			y := base[i]
			if x[i].Slot0 != y.Slot0 || x[i].Fg0 != y.Fg0 || x[i].Fg1 != y.Fg1 || x[i].Delta0 != y.Delta0 || x[i].Delta1 != y.Delta1 || x[i].Liq != y.Liq {
				return true, "", fmt.Sprintf("%s: slot0 %s vs %s, delta (%s,%s) vs (%s,%s)", x[i].Name, x[i].Slot0, y.Slot0, x[i].Delta0, x[i].Delta1, y.Delta0, y.Delta1)
			}
		}
		return false, "", ""
	}
	modes := map[string]func(r *big.Int) *big.Int{
		"low bit flipped": func(r *big.Int) *big.Int { return new(big.Int).Xor(r, one) },
		"zero":            func(r *big.Int) *big.Int { return big.NewInt(0) },
		"2^256-1":         func(r *big.Int) *big.Int { return new(big.Int).Set(maxU) },
		"minus 1 mod m":   nil,
	}
	for _, idx := range wideIdx {
		for name, f := range modes {
			idx, f, name := idx, f, name
			mmFault = func(i int, rec *mmRec) *big.Int {
				if i != idx {
					return nil
				}
				if f == nil {
					if rec.R.Sign() == 0 {
						return new(big.Int).Sub(rec.M, one)
					}
					return new(big.Int).Sub(rec.R, one)
				}
				return f(rec.R)
			}
			mmLog = nil
			x := runCanary(big.NewInt(2000), big.NewInt(1000), up, down)
			ch, rv, fd := cmp(x)
			fr = append(fr, fres{name, fmt.Sprintf("mulmod #%d %s", idx, mms[idx].Site), ch, rv, fd})
		}
	}
	mmFault = nil
	out["mulmodFaults"] = fr

	// word level sweep: the value returned by the wide getAmount1Delta is replaced by w
	var trueWord *big.Int
	amt1WordFault = func(r *big.Int) *big.Int { trueWord = r; return nil }
	mmLog = nil
	runCanary(big.NewInt(2000), big.NewInt(1000), up, down)
	out["trueWideAmountIn"] = trueWord.String()
	out["trueWideAmountInBits"] = trueWord.BitLen()
	type wres struct{ W string `json:"faultyWord"`; Changed bool `json:"readBackChanged"`; Why string `json:"why,omitempty"` }
	var wr []wres
	sweep := []*big.Int{big.NewInt(0), big.NewInt(1), big.NewInt(1993), big.NewInt(1994), big.NewInt(1995), big.NewInt(2000), big.NewInt(1 << 20),
		new(big.Int).Lsh(one, 64), new(big.Int).Sub(new(big.Int).Lsh(one, 127), one), new(big.Int).Lsh(one, 127), new(big.Int).Lsh(one, 159),
		new(big.Int).Sub(trueWord, new(big.Int).Lsh(one, 33)), new(big.Int).Xor(trueWord, one), new(big.Int).Add(trueWord, one), new(big.Int).Rsh(trueWord, 1), maxU}
	for _, wv := range sweep {
		wv := wv
		amt1WordFault = func(r *big.Int) *big.Int { return wv }
		mmLog = nil
		x := runCanary(big.NewInt(2000), big.NewInt(1000), up, down)
		ch, rv, fd := cmp(x)
		why := fd
		if rv != "" {
			why = "revert: " + rv
		}
		wr = append(wr, wres{wv.String(), ch, why})
	}
	out["wordSweep amountSpecified=2000"] = wr
	// random sweep to test the bound "changed iff w <= 1994"
	rng := rand.New(rand.NewSource(4040))
	viol := 0
	nn := 0
	for i := 0; i < 20000; i++ {
		bits := rng.Intn(257)
		wv := new(big.Int).Rand(rng, new(big.Int).Lsh(one, uint(bits)))
		if wv.Cmp(trueWord) == 0 {
			continue
		}
		amt1WordFault = func(r *big.Int) *big.Int { return wv }
		mmLog = nil
		x := runCanary(big.NewInt(2000), big.NewInt(1000), up, down)
		ch, _, _ := cmp(x)
		nn++
		if ch != (wv.Cmp(big.NewInt(1994)) <= 0) {
			viol++
		}
	}
	out["boundTest"] = map[string]interface{}{"claim": "read-back changes iff faulty word <= 1994", "randomWords": nn, "violations": viol}

	// what input closes the band below 2^127: the largest exact input the casts allow
	amt1WordFault = nil
	type big2 struct{ In string; Result []Step }
	maxIn := new(big.Int).Sub(new(big.Int).Lsh(one, 127), one)
	mmLog = nil
	bigRun := runCanary(maxIn, big.NewInt(1000), up, down)
	out["canaryWithMaxExactInput"] = map[string]interface{}{"amountSpecified": "-" + maxIn.String(), "steps": bigRun}
	// detection threshold with the max input
	thr := mulDivPlain(maxIn, big.NewInt(997000), million)
	out["thresholdWithMaxInput"] = thr.String()
	// faulty word just under and over that threshold
	var wr2 []wres
	for _, wv := range []*big.Int{new(big.Int).Sub(thr, one), thr, new(big.Int).Add(thr, one), new(big.Int).Lsh(one, 126), big.NewInt(1995)} {
		wv := wv
		amt1WordFault = func(r *big.Int) *big.Int { return wv }
		mmLog = nil
		x := runCanary(maxIn, big.NewInt(1000), up, down)
		changed := digest(x) != digest(bigRun)
		why := ""
		for _, s := range x {
			if s.Name == "REVERT" {
				why = "revert: " + s.Revert
			}
		}
		wr2 = append(wr2, wres{wv.String(), changed, why})
	}
	amt1WordFault = nil
	out["wordSweep amountSpecified=2^127-1"] = wr2

	// fee 0 variant: amountRemainingLessFee equals the whole input, so the threshold is 2^127-1 exactly
	canaryFee = 0
	mmLog = nil
	zf := runCanary(maxIn, big.NewInt(1000), up, down)
	var wr3 []wres
	for _, wv := range []*big.Int{new(big.Int).Sub(maxIn, one), maxIn, new(big.Int).Add(maxIn, one), big.NewInt(1995), new(big.Int).Lsh(one, 200)} {
		wv := wv
		amt1WordFault = func(r *big.Int) *big.Int { return wv }
		mmLog = nil
		x := runCanary(maxIn, big.NewInt(1000), up, down)
		why := ""
		for _, s := range x {
			if s.Name == "REVERT" {
				why = "revert: " + s.Revert
			}
		}
		wr3 = append(wr3, wres{wv.String(), digest(x) != digest(zf), why})
	}
	amt1WordFault = nil
	canaryFee = 3000
	out["canaryFeeZeroMaxInput"] = map[string]interface{}{"fee": 0, "amountSpecified": "-" + maxIn.String(), "steps": zf, "wordSweep": wr3}

	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", " ")
	enc.Encode(out)
}

func mulDivPlain(a, b, d *big.Int) *big.Int { return new(big.Int).Quo(new(big.Int).Mul(a, b), d) }
