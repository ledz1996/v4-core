// Recomputes opcode results from operands with holiman/uint256, calling the library
// the way go-ethereum core/vm/instructions.go (tag v1.17.9) does. Input lines:
// OP a b c (hex, a is the top of the stack). Output: one hex word per line.
package main

import (
	"bufio"
	"fmt"
	"os"
	"strings"

	"github.com/holiman/uint256"
)

func h(s string) *uint256.Int {
	z, err := uint256.FromHex(s)
	if err != nil {
		panic(s + ": " + err.Error())
	}
	return z
}

func flag(b bool) *uint256.Int {
	if b {
		return uint256.NewInt(1)
	}
	return uint256.NewInt(0)
}

func shl(shift, value *uint256.Int) *uint256.Int {
	v := value.Clone()
	if shift.LtUint64(256) {
		v.Lsh(v, uint(shift.Uint64()))
	} else {
		v.Clear()
	}
	return v
}
func shr(shift, value *uint256.Int) *uint256.Int {
	v := value.Clone()
	if shift.LtUint64(256) {
		v.Rsh(v, uint(shift.Uint64()))
	} else {
		v.Clear()
	}
	return v
}
func sar(shift, value *uint256.Int) *uint256.Int {
	v := value.Clone()
	if shift.GtUint64(256) {
		if v.Sign() >= 0 {
			v.Clear()
		} else {
			v.SetAllOne()
		}
		return v
	}
	v.SRsh(v, uint(shift.Uint64()))
	return v
}
func signext(back, num *uint256.Int) *uint256.Int {
	v := num.Clone()
	v.ExtendSign(v, back)
	return v
}

func eval(op string, x, y, z *uint256.Int) *uint256.Int {
	r := new(uint256.Int)
	switch op {
	case "ADD":
		return r.Add(x, y)
	case "MUL":
		return r.Mul(x, y)
	case "SUB":
		return r.Sub(x, y)
	case "DIV":
		return r.Div(x, y)
	case "SDIV":
		return r.SDiv(x, y)
	case "MOD":
		return r.Mod(x, y)
	case "SMOD":
		return r.SMod(x, y)
	case "EXP":
		return r.Exp(x, y)
	case "SIGNEXTEND":
		return signext(x, y)
	case "LT":
		return flag(x.Lt(y))
	case "GT":
		return flag(x.Gt(y))
	case "SLT":
		return flag(x.Slt(y))
	case "SGT":
		return flag(x.Sgt(y))
	case "EQ":
		return flag(x.Eq(y))
	case "AND":
		return r.And(x, y)
	case "OR":
		return r.Or(x, y)
	case "XOR":
		return r.Xor(x, y)
	case "BYTE":
		v := y.Clone()
		return v.Byte(x)
	case "SHL":
		return shl(x, y)
	case "SHR":
		return shr(x, y)
	case "SAR":
		return sar(x, y)
	case "ISZERO":
		return flag(x.IsZero())
	case "NOT":
		return r.Not(x)
	case "ADDMOD":
		return r.AddMod(x, y, z)
	case "MULMOD":
		return r.MulMod(x, y, z)
	case "SIGNEXT_CHAIN":
		p := sar(uint256.NewInt(128), signext(uint256.NewInt(15), x))
		sh := new(uint256.Int).And(y, uint256.NewInt(0xff))
		q := signext(uint256.NewInt(2), shr(sh, x))
		return r.Add(p, q)
	case "DIVUP":
		d := new(uint256.Int).Div(x, y)
		m := new(uint256.Int).Mod(x, y)
		return r.Add(d, flag(m.Gt(uint256.NewInt(0))))
	case "MULDIV512":
		prod0 := new(uint256.Int).Mul(x, y)
		all := new(uint256.Int).Not(uint256.NewInt(0))
		mm := new(uint256.Int).MulMod(x, y, all)
		prod1 := new(uint256.Int).Sub(mm, prod0)
		prod1.Sub(prod1, flag(mm.Lt(prod0)))
		rem := new(uint256.Int).MulMod(x, y, z)
		prod1.Xor(prod1, rem)
		return r.Add(prod1, prod0)
	}
	return nil
}

func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for sc.Scan() {
		f := strings.Fields(sc.Text())
		if len(f) != 4 {
			continue
		}
		r := eval(f[0], h(f[1]), h(f[2]), h(f[3]))
		if r == nil {
			fmt.Fprintln(w, "SKIP")
		} else {
			fmt.Fprintln(w, r.Hex())
		}
	}
}
