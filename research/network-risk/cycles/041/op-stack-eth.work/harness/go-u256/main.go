// Runs the uint256 calls of go-ethereum's core/vm instructions (opDiv, opSdiv, opMod, opSmod, opAddmod, opMulmod, opExp, opSignExtend,
// opLt, opGt, opSlt, opSgt, opEq, opByte, opSHL, opSHR, opSAR) on operands read from stdin, with holiman/uint256 at the version the
// op-program release pins. One line per case: OP a b c (hex). Prints the result word.
package main

import (
	"bufio"
	"fmt"
	"os"
	"strings"

	"github.com/holiman/uint256"
)

func p(s string) *uint256.Int {
	s = strings.TrimLeft(s, "0")
	if s == "" {
		s = "0"
	}
	x, err := uint256.FromHex("0x" + s)
	if err != nil {
		panic(err)
	}
	return x
}
func b2u(b bool) *uint256.Int {
	if b {
		return uint256.NewInt(1)
	}
	return uint256.NewInt(0)
}
func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for sc.Scan() {
		f := strings.Fields(sc.Text())
		if len(f) == 0 {
			continue
		}
		a := p(f[1])
		b := uint256.NewInt(0)
		c := uint256.NewInt(0)
		if len(f) > 2 {
			b = p(f[2])
		}
		if len(f) > 3 {
			c = p(f[3])
		}
		r := new(uint256.Int)
		switch f[0] {
		case "ADD":
			r.Add(a, b)
		case "MUL":
			r.Mul(a, b)
		case "SUB":
			r.Sub(a, b)
		case "DIV":
			r.Div(a, b)
		case "SDIV":
			r.SDiv(a, b)
		case "MOD":
			r.Mod(a, b)
		case "SMOD":
			r.SMod(a, b)
		case "ADDMOD":
			r.AddMod(a, b, c)
		case "MULMOD":
			r.MulMod(a, b, c)
		case "EXP":
			r.Exp(a, b)
		case "SIGNEXTEND":
			r.ExtendSign(b, a)
		case "LT":
			r = b2u(a.Lt(b))
		case "GT":
			r = b2u(a.Gt(b))
		case "SLT":
			r = b2u(a.Slt(b))
		case "SGT":
			r = b2u(a.Sgt(b))
		case "EQ":
			r = b2u(a.Eq(b))
		case "BYTE":
			r.Set(b).Byte(a)
		case "SHL":
			if a.LtUint64(256) {
				r.Lsh(b, uint(a.Uint64()))
			} else {
				r.Clear()
			}
		case "SHR":
			if a.LtUint64(256) {
				r.Rsh(b, uint(a.Uint64()))
			} else {
				r.Clear()
			}
		case "SAR":
			if a.GtUint64(256) {
				if b.Sign() >= 0 {
					r.Clear()
				} else {
					r.SetAllOne()
				}
			} else {
				r.SRsh(b, uint(a.Uint64()))
			}
		default:
			panic(f[0])
		}
		fmt.Fprintf(w, "%064x\n", r.Bytes32())
	}
}
