// Reference for the verifier: EVM semantics of DIV, MOD, ADDMOD, MULMOD, LT, GT, SLT, SGT,
// SHL, SHR, SAR written from the Yellow Paper definitions on Go math/big.
// Reads "<op> a b c tag" lines on stdin, writes "<result hex>" per line.
package main

import (
	"bufio"
	"fmt"
	"math/big"
	"os"
	"strings"
)

var M = new(big.Int).Lsh(big.NewInt(1), 256)
var H = new(big.Int).Lsh(big.NewInt(1), 255)

func signed(x *big.Int) *big.Int {
	if x.Cmp(H) >= 0 {
		return new(big.Int).Sub(x, M)
	}
	return new(big.Int).Set(x)
}
func b2i(b bool) *big.Int {
	if b {
		return big.NewInt(1)
	}
	return big.NewInt(0)
}
func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for sc.Scan() {
		f := strings.Fields(sc.Text())
		a, _ := new(big.Int).SetString(f[1], 16)
		b, _ := new(big.Int).SetString(f[2], 16)
		c, _ := new(big.Int).SetString(f[3], 16)
		r := new(big.Int)
		switch f[0] {
		case "div":
			if b.Sign() != 0 {
				r.Quo(a, b)
			}
		case "mod":
			if b.Sign() != 0 {
				r.Rem(a, b)
			}
		case "addmod":
			if c.Sign() != 0 {
				r.Add(a, b)
				r.Rem(r, c)
			}
		case "mulmod":
			if c.Sign() != 0 {
				r.Mul(a, b)
				r.Rem(r, c)
			}
		case "lt":
			r = b2i(a.Cmp(b) < 0)
		case "gt":
			r = b2i(a.Cmp(b) > 0)
		case "slt":
			r = b2i(signed(a).Cmp(signed(b)) < 0)
		case "sgt":
			r = b2i(signed(a).Cmp(signed(b)) > 0)
		case "shl": // a = shift, b = value
			if a.Cmp(big.NewInt(256)) < 0 {
				r.Lsh(b, uint(a.Uint64()))
				r.Mod(r, M)
			}
		case "shr":
			if a.Cmp(big.NewInt(256)) < 0 {
				r.Rsh(b, uint(a.Uint64()))
			}
		case "sar":
			s := signed(b)
			if a.Cmp(big.NewInt(256)) < 0 {
				r.Rsh(s, uint(a.Uint64())) // big.Int Rsh on negatives rounds toward -inf
			} else if s.Sign() < 0 {
				r.SetInt64(-1)
			}
			r.Mod(r, M)
		default:
			panic(f[0])
		}
		fmt.Fprintf(w, "%x\n", r)
	}
}
