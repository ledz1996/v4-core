// Driver for an instrumented copy of holiman/uint256. It calls the library the way go-ethereum's
// core/vm/instructions.go does (z.MulMod(x, y, z), z.AddMod(x, y, z), y.Div(x, y), y.SDiv(x, y), y.Mod(x, y),
// y.SMod(x, y), y.Mul(x, y)), with the same aliasing of the result and the last operand.
// Input: lines "OP a b c" (hex words, a is the top of the stack). MULDIV512 and DIVUP are the battery's sequences.
// usage: driver -in vectors.txt [-cov out.json] [-res out.txt] [-base cov.json -new out.txt] [-fault site:value]
package main

import (
	"bufio"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"sort"
	"strings"
	"sync/atomic"
	"syscall"
	"time"

	"github.com/holiman/uint256"
)

// progress counts finished operations; the watchdog ends the run with exit code 3 when one operation has used
// more than two seconds of processor time (a planted fault can make reduce4's final loop run for 2^64 rounds).
var progress atomic.Uint64

func cpuSeconds() float64 {
	var ru syscall.Rusage
	syscall.Getrusage(syscall.RUSAGE_SELF, &ru)
	return float64(ru.Utime.Sec) + float64(ru.Utime.Usec)/1e6
}

// The limit is on processor time of this process, not on wall time, so a busy machine cannot make a run look endless.
func watchdog() {
	last, at := uint64(0), cpuSeconds()
	for {
		time.Sleep(100 * time.Millisecond)
		p, now := progress.Load(), cpuSeconds()
		if p != last {
			last, at = p, now
		} else if now-at > 2.0 {
			fmt.Fprintln(os.Stderr, "no end: one operation used more than two seconds of processor time")
			os.Exit(3)
		}
	}
}

var opID = map[string]int{"MULMOD": 1, "ADDMOD": 2, "DIV": 3, "SDIV": 4, "MOD": 5, "SMOD": 6, "MUL": 7}

func run(op string, a, b, c *uint256.Int) *uint256.Int {
	progress.Add(1)
	uint256.CovOp = opID[op]
	uint256.CovD = 0
	uint256.CovI = 0
	uint256.CovJ = 0
	x, y, z := new(uint256.Int).Set(a), new(uint256.Int).Set(b), new(uint256.Int).Set(c)
	switch op {
	case "MULMOD":
		z.MulMod(x, y, z)
		return z
	case "ADDMOD":
		z.AddMod(x, y, z)
		return z
	case "DIV":
		y.Div(x, y)
	case "SDIV":
		y.SDiv(x, y)
	case "MOD":
		y.Mod(x, y)
	case "SMOD":
		y.SMod(x, y)
	case "MUL":
		y.Mul(x, y)
	}
	return y
}

func main() {
	in := flag.String("in", "", "")
	covOut := flag.String("cov", "", "")
	resOut := flag.String("res", "", "")
	base := flag.String("base", "", "")
	newOut := flag.String("new", "", "")
	fault := flag.String("fault", "", "")
	flag.Parse()
	if *fault != "" {
		fmt.Sscanf(*fault, "%d:%d:%d:%d", &uint256.CovFault, &uint256.CovForce, &uint256.CovFaultD, &uint256.CovFaultI)
	}
	if *fault != "" {
		go watchdog()
	}
	seen := map[[5]int]bool{}
	if *base != "" {
		var rows [][6]uint64
		data, _ := os.ReadFile(*base)
		json.Unmarshal(data, &rows)
		for _, r := range rows {
			if r[4] != 0 {
				seen[[5]int{int(r[0]), int(r[1]), int(r[2]), int(r[3]), 0}] = true
			}
			if r[5] != 0 {
				seen[[5]int{int(r[0]), int(r[1]), int(r[2]), int(r[3]), 1}] = true
			}
		}
	}
	f, err := os.Open(*in)
	if err != nil {
		panic(err)
	}
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	var res *bufio.Writer
	if *resOut != "" {
		rf, _ := os.Create(*resOut)
		defer rf.Close()
		res = bufio.NewWriter(rf)
		defer res.Flush()
	}
	var nw *bufio.Writer
	if *newOut != "" {
		nf, _ := os.Create(*newOut)
		defer nf.Close()
		nw = bufio.NewWriter(nf)
		defer nw.Flush()
	}
	perVec := *newOut != ""
	total := map[uint256.CovKey]*[2]uint64{}
	line := 0
	one := uint256.NewInt(1)
	for sc.Scan() {
		p := strings.Fields(sc.Text())
		line++
		if len(p) < 4 {
			continue
		}
		a, _ := uint256.FromHex(norm(p[1]))
		b, _ := uint256.FromHex(norm(p[2]))
		c, _ := uint256.FromHex(norm(p[3]))
		var out *uint256.Int
		if p[0] == "RECIP" {
			// not an opcode: prints the 320 bit reciprocal that MulMod would compute for the modulus in field 4
			progress.Add(1)
			uint256.CovOp = 1
			mu := uint256.Reciprocal(c)
			if res != nil {
				fmt.Fprintf(res, "%016x%016x%016x%016x%016x\n", mu[4], mu[3], mu[2], mu[1], mu[0])
			}
			continue
		}
		switch p[0] {
		case "MULDIV512":
			prod0 := run("MUL", a, b, c)
			mm := run("MULMOD", a, b, new(uint256.Int).SetAllOne())
			r := run("MULMOD", a, b, c)
			prod1 := new(uint256.Int).Sub(mm, prod0)
			if mm.Lt(prod0) {
				prod1.Sub(prod1, one)
			}
			out = new(uint256.Int).Xor(prod1, r)
			out.Add(out, prod0)
		case "DIVUP":
			m := run("MOD", a, b, c)
			out = run("DIV", a, b, c)
			if !m.IsZero() {
				out = new(uint256.Int).Add(out, one)
			}
		default:
			if opID[p[0]] == 0 {
				if res != nil {
					fmt.Fprintln(res, "-")
				}
				continue
			}
			out = run(p[0], a, b, c)
		}
		if res != nil {
			fmt.Fprintln(res, out.Hex())
		}
		if perVec {
			for k, v := range uint256.Cov {
				for pol := 0; pol < 2; pol++ {
					if v[pol] != 0 {
						kk := [5]int{k.Site, k.Op, k.D, k.I, pol}
						if !seen[kk] {
							seen[kk] = true
							fmt.Fprintf(nw, "%d %d %d %d %d %d\n", line-1, k.Site, k.Op, k.D, k.I, pol)
						}
					}
				}
				t := total[k]
				if t == nil {
					t = new([2]uint64)
					total[k] = t
				}
				t[0] += v[0]
				t[1] += v[1]
			}
			uint256.Cov = map[uint256.CovKey]*[2]uint64{}
		}
	}
	if !perVec {
		total = uint256.Cov
	}
	if *covOut != "" {
		rows := make([][6]uint64, 0, len(total))
		for k, v := range total {
			rows = append(rows, [6]uint64{uint64(k.Site), uint64(k.Op), uint64(k.D), uint64(k.I), v[0], v[1]})
		}
		sort.Slice(rows, func(i, j int) bool {
			for q := 0; q < 4; q++ {
				if rows[i][q] != rows[j][q] {
					return rows[i][q] < rows[j][q]
				}
			}
			return false
		})
		js, _ := json.Marshal(rows)
		os.WriteFile(*covOut, js, 0o644)
	}
}

func norm(h string) string {
	h = strings.TrimPrefix(h, "0x")
	h = strings.TrimLeft(h, "0")
	if h == "" {
		h = "0"
	}
	return "0x" + h
}
