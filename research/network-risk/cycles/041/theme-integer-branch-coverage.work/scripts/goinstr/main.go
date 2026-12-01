// goinstr rewrites a copy of holiman/uint256 so that every bits.Add64, bits.Sub64 and bits.Mul64 call and every
// if condition in uint256.go, mod.go and div.go goes through a counting wrapper. The wrappers (cov.go, written by
// this tool into the package) count the carry or borrow out (0 and 1), the high word of a product (zero or not) and
// both sides of each condition, keyed by site and by a context (opcode, divisor limbs, loop index). The same wrappers
// can force one site to a constant, which is how faults are planted. usage: goinstr <srcdir> <dstdir>
package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"go/ast"
	"go/format"
	"go/parser"
	"go/token"
	"os"
	"path/filepath"
	"strings"
)

type Site struct {
	ID      int    `json:"id"`
	Kind    string `json:"kind"`
	File    string `json:"file"`
	Line    int    `json:"line"`
	Col     int    `json:"col"`
	Func    string `json:"func"`
	OutUsed bool   `json:"outUsed"`
	Text    string `json:"text"`
}

func loopIDs(sites []Site) string {
	var b strings.Builder
	for _, s := range sites {
		if s.Func == "addTo" || s.Func == "subMulTo" {
			fmt.Fprintf(&b, "%d: true, ", s.ID)
		}
	}
	return b.String()
}

func knuthIDs(sites []Site) string {
	var b strings.Builder
	for _, s := range sites {
		if s.Func == "udivremKnuth" || s.Func == "udivrem2by1" {
			fmt.Fprintf(&b, "%d: true, ", s.ID)
		}
	}
	return b.String()
}

func main() {
	src, dst := os.Args[1], os.Args[2]
	os.MkdirAll(dst, 0o755)
	var sites []Site
	ents, _ := os.ReadDir(src)
	for _, e := range ents {
		n := e.Name()
		if strings.HasSuffix(n, "_test.go") || !(strings.HasSuffix(n, ".go") || n == "go.mod") {
			continue
		}
		data, _ := os.ReadFile(filepath.Join(src, n))
		if n != "uint256.go" && n != "mod.go" && n != "div.go" {
			os.WriteFile(filepath.Join(dst, n), data, 0o644)
			continue
		}
		lines := strings.Split(string(data), "\n")
		fset := token.NewFileSet()
		f, err := parser.ParseFile(fset, n, data, parser.ParseComments)
		if err != nil {
			panic(err)
		}
		for _, d := range f.Decls {
			fd, ok := d.(*ast.FuncDecl)
			if !ok || fd.Body == nil {
				continue
			}
			fn := fd.Name.Name
			add := func(kind string, pos token.Pos, used bool) int {
				p := fset.Position(pos)
				id := len(sites)
				sites = append(sites, Site{id, kind, n, p.Line, p.Column, fn, used, strings.TrimSpace(lines[p.Line-1])})
				return id
			}
			wrap := func(call *ast.CallExpr, used bool) {
				sel, ok := call.Fun.(*ast.SelectorExpr)
				if !ok {
					return
				}
				x, ok := sel.X.(*ast.Ident)
				if !ok || x.Name != "bits" {
					return
				}
				var kind, name string
				switch sel.Sel.Name {
				case "Add64":
					kind, name = "add", "covAdd"
				case "Sub64":
					kind, name = "sub", "covSub"
				case "Mul64":
					kind, name = "mul", "covMul"
				default:
					return
				}
				id := add(kind, call.Pos(), used)
				call.Fun = ast.NewIdent(name)
				call.Args = append([]ast.Expr{&ast.BasicLit{Kind: token.INT, Value: fmt.Sprint(id)}}, call.Args...)
			}
			ast.Inspect(fd.Body, func(nd ast.Node) bool {
				switch s := nd.(type) {
				case *ast.AssignStmt:
					if len(s.Rhs) == 1 && len(s.Lhs) == 2 {
						if call, ok := s.Rhs[0].(*ast.CallExpr); ok {
							used := true
							if id, ok := s.Lhs[1].(*ast.Ident); ok && id.Name == "_" {
								used = false
							}
							if sel, ok := call.Fun.(*ast.SelectorExpr); ok && sel.Sel.Name == "Mul64" {
								if id, ok := s.Lhs[0].(*ast.Ident); ok && id.Name == "_" {
									used = false
								} else {
									used = true
								}
							}
							wrap(call, used)
						}
					}
				case *ast.IfStmt:
					id := add("if", s.Cond.Pos(), true)
					s.Cond = &ast.CallExpr{Fun: ast.NewIdent("covIf"), Args: []ast.Expr{&ast.BasicLit{Kind: token.INT, Value: fmt.Sprint(id)}, s.Cond}}
				}
				return true
			})
		}
		var buf bytes.Buffer
		if err := format.Node(&buf, fset, f); err != nil {
			panic(err)
		}
		out := buf.String()
		// context hooks: divisor and dividend length in udivrem, loop index in addTo and subMulTo
		out = strings.Replace(out, "\tshift := uint(bits.LeadingZeros64(d[dLen-1]))\n", "\tCovD = dLen\n\tshift := uint(bits.LeadingZeros64(d[dLen-1]))\n", 1)
		out = strings.Replace(out, "\tfor j := len(u) - len(d) - 1; j >= 0; j-- {\n", "\tfor j := len(u) - len(d) - 1; j >= 0; j-- {\n\t\tCovJ = j\n", 1)
		out = strings.Replace(out, "\tfor i := 0; i < len(y); i++ {\n\t\tx[i], carry = covAdd(", "\tfor i := 0; i < len(y); i++ {\n\t\tCovI = i\n\t\tx[i], carry = covAdd(", 1)
		out = strings.Replace(out, "\tfor i := 0; i < len(y); i++ {\n\t\ts, carry1 := covSub(", "\tfor i := 0; i < len(y); i++ {\n\t\tCovI = i\n\t\ts, carry1 := covSub(", 1)
		os.WriteFile(filepath.Join(dst, n), []byte(out), 0o644)
	}
	js, _ := json.MarshalIndent(sites, "", " ")
	os.WriteFile(filepath.Join(dst, "sites.json"), js, 0o644)
	cov := `package uint256

import "math/bits"

// Counting wrappers written by goinstr. Key: site, context. Value: count of outcome 0 and outcome 1.
type CovKey struct{ Site, Op, D, I int }

var (
	Cov       = map[CovKey]*[2]uint64{}
	CovOp     int // set by the driver: which opcode is running
	CovD      int // divisor limbs of the running udivrem, 0 outside
	CovI      int // loop index inside addTo and subMulTo
	CovJ      int // quotient digit position inside udivremKnuth
	CovFault  = -1 // site whose outcome is forced
	CovFaultD = -1 // only when the divisor has this many limbs (-1: any)
	CovFaultI = -1 // only at this loop index (-1: any)
	CovForce  uint64
	CovOn     = true
	CovNSites = ` + fmt.Sprint(len(sites)) + `
	loopSite  = map[int]bool{` + loopIDs(sites) + `}
	knuthSite = map[int]bool{` + knuthIDs(sites) + `}
)

func covHit(site int, v uint64) {
	if !CovOn {
		return
	}
	k := CovKey{site, CovOp, CovD, covCtx(site)}
	c := Cov[k]
	if c == nil {
		c = new([2]uint64)
		Cov[k] = c
	}
	c[v]++
}

// covCtx is the last key column: 10 * quotient digit position + limb index for the sites of the Knuth loop and the
// two limb loops it calls, 0 elsewhere.
func covCtx(site int) int {
	if loopSite[site] {
		return 10*CovJ + CovI
	}
	if knuthSite[site] {
		return 10 * CovJ
	}
	return 0
}

func CovSetLoopSites(ids []int) {
	for _, i := range ids {
		loopSite[i] = true
	}
}

func covF(site int) bool {
	if site != CovFault || (CovFaultD >= 0 && CovFaultD != CovD) {
		return false
	}
	return CovFaultI < 0 || CovFaultI == covCtx(site)
}

func covAdd(site int, x, y, c uint64) (uint64, uint64) {
	s, co := bits.Add64(x, y, c)
	covHit(site, co)
	if covF(site) {
		co = CovForce
	}
	return s, co
}

func covSub(site int, x, y, b uint64) (uint64, uint64) {
	s, bo := bits.Sub64(x, y, b)
	covHit(site, bo)
	if covF(site) {
		bo = CovForce
	}
	return s, bo
}

func covMul(site int, x, y uint64) (uint64, uint64) {
	hi, lo := bits.Mul64(x, y)
	if hi != 0 {
		covHit(site, 1)
	} else {
		covHit(site, 0)
	}
	return hi, lo
}

func covIf(site int, c bool) bool {
	if c {
		covHit(site, 1)
	} else {
		covHit(site, 0)
	}
	if covF(site) {
		return CovForce != 0
	}
	return c
}
`
	os.WriteFile(filepath.Join(dst, "cov.go"), []byte(cov), 0o644)
	fmt.Println(len(sites), "sites")
}
