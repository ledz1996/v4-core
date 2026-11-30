// R2 case generator and checker. Standard library only. The reference is math/big.
// gen <seed> <n> <cases.bin> <expected.bin>     writes n seeded cases plus the fixed edge families
// cmp <cases.bin> <expected.bin> <got.bin>      reports mismatches
package main

import (
	"bufio"
	"bytes"
	"fmt"
	"math/big"
	"math/rand"
	"os"
	"strconv"
)

var one = big.NewInt(1)
var W = new(big.Int).Lsh(one, 256)
var MASK = new(big.Int).Sub(W, one)

func le(x *big.Int) []byte {
	b := make([]byte, 32)
	be := x.Bytes()
	for i := 0; i < len(be); i++ {
		b[i] = be[len(be)-1-i]
	}
	return b
}
func s(x *big.Int) *big.Int {
	if x.Bit(255) == 1 {
		return new(big.Int).Sub(x, W)
	}
	return x
}
func u(x *big.Int) *big.Int { return new(big.Int).And(x, MASK) }

// EVM semantics of the six operations, from the Yellow Paper definitions.
func ref(op int, a, b, c *big.Int) *big.Int {
	z := new(big.Int)
	switch op {
	case 0:
		if b.Sign() == 0 {
			return z
		}
		return z.Quo(a, b)
	case 1:
		if b.Sign() == 0 {
			return z
		}
		return z.Rem(a, b)
	case 2:
		if c.Sign() == 0 {
			return z
		}
		return z.Rem(new(big.Int).Mul(a, b), c)
	case 3:
		if c.Sign() == 0 {
			return z
		}
		return z.Rem(new(big.Int).Add(a, b), c)
	case 4:
		if b.Sign() == 0 {
			return z
		}
		return u(z.Quo(s(a), s(b))) // truncated
	case 5:
		if b.Sign() == 0 {
			return z
		}
		return u(z.Rem(s(a), s(b))) // sign of dividend
	}
	panic("op")
}

// A plain Knuth algorithm D in base 2^64 used only to learn whether a case needs the add back step,
// so that the generator can make sure such cases are present. It is not the reference.
func addBack(uu, vv *big.Int) bool {
	if vv.Sign() == 0 || uu.Cmp(vv) < 0 {
		return false
	}
	B := new(big.Int).Lsh(one, 64)
	n := (vv.BitLen() + 63) / 64
	if n < 2 {
		return false
	}
	sh := uint(n*64 - vv.BitLen())
	v := new(big.Int).Lsh(vv, sh)
	un := new(big.Int).Lsh(uu, sh)
	m := (un.BitLen()+63)/64 - n
	if m < 0 {
		return false
	}
	limb := func(x *big.Int, i int) *big.Int {
		return new(big.Int).And(new(big.Int).Rsh(x, uint(64*i)), new(big.Int).Sub(B, one))
	}
	v1, v2 := limb(v, n-1), limb(v, n-2)
	hit := false
	for j := m; j >= 0; j-- {
		top := new(big.Int).Add(new(big.Int).Lsh(limb(un, j+n), 64), limb(un, j+n-1))
		qhat := new(big.Int).Quo(top, v1)
		rhat := new(big.Int).Rem(top, v1)
		for qhat.Cmp(B) >= 0 || new(big.Int).Mul(qhat, v2).Cmp(new(big.Int).Add(new(big.Int).Lsh(rhat, 64), limb(un, j+n-2))) > 0 {
			qhat.Sub(qhat, one)
			rhat.Add(rhat, v1)
			if rhat.Cmp(B) >= 0 {
				break
			}
		}
		t := new(big.Int).Sub(un, new(big.Int).Lsh(new(big.Int).Mul(qhat, v), uint(64*j)))
		if t.Sign() < 0 {
			hit = true
			t.Add(t, new(big.Int).Lsh(v, uint(64*j)))
		}
		un = t
	}
	return hit
}

type cse struct {
	op      int
	a, b, c *big.Int
}

func main() {
	switch os.Args[1] {
	case "gen":
		seed, _ := strconv.ParseInt(os.Args[2], 10, 64)
		n, _ := strconv.Atoi(os.Args[3])
		r := rand.New(rand.NewSource(seed))
		rb := func(bits int) *big.Int {
			if bits <= 0 {
				return big.NewInt(0)
			}
			return new(big.Int).Rand(r, new(big.Int).Lsh(one, uint(bits)))
		}
		pat := func() *big.Int { // limb patterns: zero, all ones, one bit, random
			x := new(big.Int)
			for i := 0; i < 4; i++ {
				var l *big.Int
				switch r.Intn(6) {
				case 0:
					l = big.NewInt(0)
				case 1:
					l = new(big.Int).SetUint64(^uint64(0))
				case 2:
					l = new(big.Int).Lsh(one, uint(r.Intn(64)))
				case 3:
					l = new(big.Int).SetUint64(uint64(r.Intn(4)))
				default:
					l = new(big.Int).SetUint64(r.Uint64())
				}
				x.Or(x, new(big.Int).Lsh(l, uint(64*i)))
			}
			return x
		}
		near := func(x *big.Int) *big.Int { return u(new(big.Int).Add(x, big.NewInt(int64(r.Intn(7)-3)))) }
		var cs []cse
		add := func(op int, a, b, c *big.Int) { cs = append(cs, cse{op, u(a), u(b), u(c)}) }
		Q96 := new(big.Int).Lsh(one, 96)
		Q128 := new(big.Int).Lsh(one, 128)
		L0, _ := new(big.Int).SetString("111784961187105461123044393390", 10)
		spLo, _ := new(big.Int).SetString("249827439116968746553502782595956059949443473610", 10)
		spHi, _ := new(big.Int).SetString("1285674193525225960931428818329612294805955579966", 10)
		diff := new(big.Int).Sub(spHi, spLo)
		// fixed edges
		edges := []*big.Int{big.NewInt(0), big.NewInt(1), big.NewInt(2), MASK, new(big.Int).Sub(MASK, one), new(big.Int).Lsh(one, 255), new(big.Int).Sub(new(big.Int).Lsh(one, 255), one), Q96, Q128, new(big.Int).Lsh(one, 64), new(big.Int).Sub(new(big.Int).Lsh(one, 64), one), new(big.Int).Lsh(one, 192), L0, diff, big.NewInt(997000), big.NewInt(1000000)}
		for _, a := range edges {
			for _, b := range edges {
				for op := 0; op < 6; op++ {
					if op == 2 || op == 3 {
						for _, c := range edges {
							add(op, a, b, c)
						}
					} else {
						add(op, a, b, big.NewInt(0))
					}
				}
			}
		}
		// site B: the three MULMODs and the DIVs of FullMath.mulDiv(liquidity, priceDifference, 2^96) and its rounding MULMOD
		for i := 0; i < n/8; i++ {
			L := near(L0)
			if i%3 == 1 {
				L = rb(128)
			} else if i%3 == 2 {
				L = new(big.Int).Add(new(big.Int).Lsh(one, uint(96+r.Intn(32))), rb(60))
			}
			d := near(diff)
			if i%2 == 1 {
				d = rb(160)
			}
			add(2, L, d, MASK)                                    // FullMath.sol:24
			add(2, L, d, Q96)                                     // FullMath.sol:48 and SqrtPriceMath.sol:252
			p := new(big.Int).Mul(L, d)
			p0 := u(p)
			rem := new(big.Int).Rem(p, Q96)
			add(0, u(new(big.Int).Sub(p0, rem)), Q96, big.NewInt(0)) // FullMath.sol:67
			add(0, Q96, Q96, big.NewInt(0))                          // FullMath.sol:62
			add(0, u(new(big.Int).Neg(Q96)), Q96, big.NewInt(0))     // FullMath.sol:73
			add(0, p0, Q96, big.NewInt(0))                           // FullMath.sol:35 shape
		}
		// donate: amount * 2^128 / liquidity (Pool.sol:474, :477) and the fee step of a swap
		for i := 0; i < n/8; i++ {
			amt := rb(1 + r.Intn(127))
			liqs := []*big.Int{one, new(big.Int).Lsh(one, 127), new(big.Int).Sub(Q128, one), rb(1 + r.Intn(128)), big.NewInt(2), big.NewInt(3)}
			liq := liqs[r.Intn(len(liqs))]
			add(0, new(big.Int).Mul(amt, Q128), liq, big.NewInt(0))
			fee := big.NewInt(int64(r.Intn(1000001)))
			add(2, amt, new(big.Int).Sub(big.NewInt(1000000), fee), big.NewInt(1000000))
			add(2, amt, fee, new(big.Int).Sub(big.NewInt(1000000), fee))
		}
		// random operands of every limb count and pattern
		for i := 0; i < n; i++ {
			var a, b, c *big.Int
			switch r.Intn(3) {
			case 0:
				a, b, c = rb(r.Intn(257)), rb(r.Intn(257)), rb(r.Intn(257))
			case 1:
				a, b, c = pat(), pat(), pat()
			default:
				a, b, c = rb(256), rb(1+r.Intn(256)), rb(1+r.Intn(256))
			}
			add(r.Intn(6), a, b, c)
		}
		// division cases that need the add back correction of Knuth's algorithm D (rare under random operands)
		nab := 0
		for tries := 0; tries < 400000 && nab < n/50; tries++ {
			k := 2 + r.Intn(3) // limbs of divisor
			v := new(big.Int).Lsh(new(big.Int).Lsh(one, uint(r.Intn(64))), uint(64*(k-1)))
			v.Add(v, big.NewInt(int64(1+r.Intn(3))))
			if r.Intn(2) == 0 {
				v.Add(v, new(big.Int).Lsh(rb(64), uint(64*r.Intn(k-1))))
			}
			q := new(big.Int)
			for i := 0; i <= 4-k; i++ {
				switch r.Intn(3) {
				case 0:
					q.Or(q, new(big.Int).Lsh(new(big.Int).SetUint64(^uint64(0)), uint(64*i)))
				case 1:
					q.Or(q, new(big.Int).Lsh(new(big.Int).SetUint64(r.Uint64()), uint(64*i)))
				}
			}
			a := u(new(big.Int).Sub(new(big.Int).Mul(q, v), big.NewInt(int64(1+r.Intn(3)))))
			if tries%2 == 0 {
				a = u(new(big.Int).Add(new(big.Int).Lsh(new(big.Int).Rsh(v, 1), uint(64*(4-k))), big.NewInt(int64(r.Intn(4)))))
			}
			if addBack(a, v) {
				nab++
				add(0, a, v, big.NewInt(0))
				add(1, a, v, big.NewInt(0))
				add(4, a, v, big.NewInt(0))
				add(5, a, v, big.NewInt(0))
			}
		}
		// MULMOD cases whose 512 by 256 division needs add back
		nab2 := 0
		for tries := 0; tries < 400000 && nab2 < n/50; tries++ {
			m := pat()
			if m.BitLen() < 65 {
				continue
			}
			a, b := pat(), pat()
			if r.Intn(2) == 0 {
				a, b = rb(256), new(big.Int).Sub(m, big.NewInt(int64(1+r.Intn(3))))
			}
			if addBack(new(big.Int).Mul(u(a), u(b)), m) {
				nab2++
				add(2, a, b, m)
			}
		}
		fc, _ := os.Create(os.Args[4])
		fe, _ := os.Create(os.Args[5])
		wc, we := bufio.NewWriter(fc), bufio.NewWriter(fe)
		cnt := [6]int{}
		for _, c := range cs {
			wc.WriteByte(byte(c.op))
			wc.Write(le(c.a))
			wc.Write(le(c.b))
			wc.Write(le(c.c))
			wc.Write(make([]byte, 32))
			we.Write(le(ref(c.op, c.a, c.b, c.c)))
			cnt[c.op]++
		}
		wc.Flush()
		we.Flush()
		fmt.Printf("{\"seed\": %d, \"cases\": %d, \"udiv\": %d, \"umod\": %d, \"mulmod\": %d, \"addmod\": %d, \"sdiv\": %d, \"smod\": %d, \"addBackDivisions\": %d, \"addBackMulmods\": %d}\n", seed, len(cs), cnt[0], cnt[1], cnt[2], cnt[3], cnt[4], cnt[5], nab, nab2)
	case "cmp":
		c, _ := os.ReadFile(os.Args[2])
		e, _ := os.ReadFile(os.Args[3])
		g, _ := os.ReadFile(os.Args[4])
		n := len(e) / 32
		if len(g) != len(e) {
			fmt.Printf("{\"cases\": %d, \"error\": \"got %d bytes, expected %d\"}\n", n, len(g), len(e))
			os.Exit(1)
		}
		bad := 0
		per := [6]int{}
		first := ""
		for i := 0; i < n; i++ {
			if !bytes.Equal(e[32*i:32*i+32], g[32*i:32*i+32]) {
				bad++
				per[c[129*i]]++
				if first == "" {
					first = fmt.Sprintf("case %d op %d a=%x b=%x c=%x expected=%x got=%x (little endian)", i, c[129*i], c[129*i+1:129*i+33], c[129*i+33:129*i+65], c[129*i+65:129*i+97], e[32*i:32*i+32], g[32*i:32*i+32])
				}
			}
		}
		fmt.Printf("{\"cases\": %d, \"mismatches\": %d, \"mismatchesPerOp\": [%d,%d,%d,%d,%d,%d], \"first\": %q}\n", n, bad, per[0], per[1], per[2], per[3], per[4], per[5], first)
	}
}
