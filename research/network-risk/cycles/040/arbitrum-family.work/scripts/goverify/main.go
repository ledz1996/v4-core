// Second, independent verifier for the H2 chain of this cycle. It shares no code with the Python scripts:
// its own Keccak-f[1600] (round constants and rotation offsets generated from the rules of FIPS 202), its own RLP,
// its own Merkle Patricia proof walk and its own receipts trie (built by inserting into an in-memory trie).
// It reads only the raw JSON files that the Python scripts saved and prints one JSON line per check.
package main

import (
	"bytes"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/big"
	"math/bits"
	"os"
	"path/filepath"
	"strings"
)

// ---- keccak256 ----
var rc [24]uint64
var rot [5][5]uint

func init() {
	// round constants from the degree 8 LFSR of FIPS 202, section 3.2.5
	r := byte(1)
	for i := 0; i < 24; i++ {
		var c uint64
		for j := 0; j < 7; j++ {
			if r&1 == 1 {
				c |= 1 << ((1 << uint(j)) - 1)
			}
			hi := r & 0x80
			r <<= 1
			if hi != 0 {
				r ^= 0x71
			}
		}
		rc[i] = c
	}
	// rho offsets: (x,y) starts at (1,0), offset (t+1)(t+2)/2, next (x,y) = (y, 2x+3y)
	x, y := 1, 0
	for t := 0; t < 24; t++ {
		rot[x][y] = uint((t+1)*(t+2)/2) % 64
		x, y = y, (2*x+3*y)%5
	}
}

func keccakF(a *[25]uint64) {
	for round := 0; round < 24; round++ {
		var c [5]uint64
		for x := 0; x < 5; x++ {
			c[x] = a[x] ^ a[x+5] ^ a[x+10] ^ a[x+15] ^ a[x+20]
		}
		for x := 0; x < 5; x++ {
			d := c[(x+4)%5] ^ bits.RotateLeft64(c[(x+1)%5], 1)
			for y := 0; y < 5; y++ {
				a[x+5*y] ^= d
			}
		}
		var b [25]uint64
		for x := 0; x < 5; x++ {
			for y := 0; y < 5; y++ {
				b[y+5*((2*x+3*y)%5)] = bits.RotateLeft64(a[x+5*y], int(rot[x][y]))
			}
		}
		for x := 0; x < 5; x++ {
			for y := 0; y < 5; y++ {
				a[x+5*y] = b[x+5*y] ^ (^b[(x+1)%5+5*y] & b[(x+2)%5+5*y])
			}
		}
		a[0] ^= rc[round]
	}
}

func keccak(data []byte) []byte {
	const rate = 136
	var a [25]uint64
	p := append(append([]byte{}, data...), 0x01)
	for len(p)%rate != 0 {
		p = append(p, 0)
	}
	p[len(p)-1] |= 0x80
	for off := 0; off < len(p); off += rate {
		for i := 0; i < rate/8; i++ {
			var w uint64
			for j := 0; j < 8; j++ {
				w |= uint64(p[off+8*i+j]) << (8 * uint(j))
			}
			a[i] ^= w
		}
		keccakF(&a)
	}
	out := make([]byte, 32)
	for i := 0; i < 4; i++ {
		for j := 0; j < 8; j++ {
			out[8*i+j] = byte(a[i] >> (8 * uint(j)))
		}
	}
	return out
}

// ---- RLP ----
type item struct {
	str  []byte
	list []item
	isL  bool
}

func encLen(n int, base byte) []byte {
	if n < 56 {
		return []byte{base + byte(n)}
	}
	b := big.NewInt(int64(n)).Bytes()
	return append([]byte{base + 55 + byte(len(b))}, b...)
}
func encStr(s []byte) []byte {
	if len(s) == 1 && s[0] < 0x80 {
		return s
	}
	return append(encLen(len(s), 0x80), s...)
}
func encList(parts ...[]byte) []byte {
	body := bytes.Join(parts, nil)
	return append(encLen(len(body), 0xc0), body...)
}
func dec(b []byte) (item, []byte) {
	x := b[0]
	switch {
	case x < 0x80:
		return item{str: b[:1]}, b[1:]
	case x < 0xb8:
		n := int(x - 0x80)
		return item{str: b[1 : 1+n]}, b[1+n:]
	case x < 0xc0:
		ll := int(x - 0xb7)
		n := int(new(big.Int).SetBytes(b[1 : 1+ll]).Int64())
		return item{str: b[1+ll : 1+ll+n]}, b[1+ll+n:]
	}
	var body, rest []byte
	if x < 0xf8 {
		n := int(x - 0xc0)
		body, rest = b[1:1+n], b[1+n:]
	} else {
		ll := int(x - 0xf7)
		n := int(new(big.Int).SetBytes(b[1 : 1+ll]).Int64())
		body, rest = b[1+ll:1+ll+n], b[1+ll+n:]
	}
	it := item{isL: true}
	for len(body) > 0 {
		var c item
		c, body = dec(body)
		it.list = append(it.list, c)
	}
	return it, rest
}

func hx(s string) []byte {
	s = strings.TrimPrefix(s, "0x")
	if len(s)%2 == 1 {
		s = "0" + s
	}
	b, err := hex.DecodeString(s)
	if err != nil {
		panic(err)
	}
	return b
}
func qty(s string) []byte { return bytes.TrimLeft(hx(s), "\x00") }
func nib(b []byte) []byte {
	o := make([]byte, 0, 2*len(b))
	for _, x := range b {
		o = append(o, x>>4, x&15)
	}
	return o
}

// ---- header ----
type M = map[string]interface{}

func str(m M, k string) (string, bool) {
	v, ok := m[k]
	if !ok || v == nil {
		return "", false
	}
	return v.(string), true
}
func headerHash(h M) string {
	g := func(k string) string { s, _ := str(h, k); return s }
	parts := [][]byte{encStr(hx(g("parentHash"))), encStr(hx(g("sha3Uncles"))), encStr(hx(g("miner"))), encStr(hx(g("stateRoot"))),
		encStr(hx(g("transactionsRoot"))), encStr(hx(g("receiptsRoot"))), encStr(hx(g("logsBloom"))), encStr(qty(g("difficulty"))),
		encStr(qty(g("number"))), encStr(qty(g("gasLimit"))), encStr(qty(g("gasUsed"))), encStr(qty(g("timestamp"))),
		encStr(hx(g("extraData"))), encStr(hx(g("mixHash"))), encStr(hx(g("nonce")))}
	for _, k := range []string{"baseFeePerGas", "withdrawalsRoot", "blobGasUsed", "excessBlobGas", "parentBeaconBlockRoot", "requestsHash"} {
		s, ok := str(h, k)
		if !ok {
			break
		}
		if k == "baseFeePerGas" || k == "blobGasUsed" || k == "excessBlobGas" {
			parts = append(parts, encStr(qty(s)))
		} else {
			parts = append(parts, encStr(hx(s)))
		}
	}
	return "0x" + hex.EncodeToString(keccak(encList(parts...)))
}

// ---- proof walk ----
func walk(root []byte, key []byte, proof []interface{}) ([]byte, error) {
	path := nib(keccak(key))
	want := root
	i := 0
	for d, p := range proof {
		raw := hx(p.(string))
		if !bytes.Equal(keccak(raw), want) {
			return nil, fmt.Errorf("node %d hash mismatch", d)
		}
		n, _ := dec(raw)
		if len(n.list) == 17 {
			if i == len(path) {
				return n.list[16].str, nil
			}
			c := n.list[path[i]]
			i++
			if len(c.str) == 0 && !c.isL {
				return nil, nil
			}
			if c.isL {
				return nil, fmt.Errorf("inline child not handled")
			}
			want = c.str
		} else if len(n.list) == 2 {
			hp := nib(n.list[0].str)
			seg := hp[2:]
			if hp[0]&1 == 1 {
				seg = hp[1:]
			}
			if len(path)-i < len(seg) || !bytes.Equal(path[i:i+len(seg)], seg) {
				return nil, nil
			}
			i += len(seg)
			if hp[0]&2 == 2 {
				if i != len(path) {
					return nil, fmt.Errorf("leaf short")
				}
				return n.list[1].str, nil
			}
			want = n.list[1].str
		} else {
			return nil, fmt.Errorf("bad node")
		}
	}
	return nil, fmt.Errorf("proof ends early")
}

// ---- trie by insertion ----
type node struct {
	kind     int // 0 empty, 1 leaf, 2 ext, 3 branch
	path     []byte
	val      []byte
	child    *node
	children [16]*node
}

func insert(n *node, k []byte, v []byte) *node {
	if n == nil {
		return &node{kind: 1, path: k, val: v}
	}
	switch n.kind {
	case 3:
		if len(k) == 0 {
			n.val = v
			return n
		}
		n.children[k[0]] = insert(n.children[k[0]], k[1:], v)
		return n
	default:
		c := 0
		for c < len(n.path) && c < len(k) && n.path[c] == k[c] {
			c++
		}
		if n.kind == 1 && c == len(n.path) && c == len(k) {
			n.val = v
			return n
		}
		if n.kind == 2 && c == len(n.path) {
			n.child = insert(n.child, k[c:], v)
			return n
		}
		br := &node{kind: 3}
		// put the old node below the branch
		if n.kind == 1 {
			if c == len(n.path) {
				br.val = n.val
			} else {
				br.children[n.path[c]] = &node{kind: 1, path: n.path[c+1:], val: n.val}
			}
		} else {
			if len(n.path)-c == 1 {
				br.children[n.path[c]] = n.child
			} else {
				br.children[n.path[c]] = &node{kind: 2, path: n.path[c+1:], child: n.child}
			}
		}
		if c == len(k) {
			br.val = v
		} else {
			br.children[k[c]] = &node{kind: 1, path: k[c+1:], val: v}
		}
		if c == 0 {
			return br
		}
		return &node{kind: 2, path: k[:c], child: br}
	}
}
func hp(path []byte, leaf bool) []byte {
	f := byte(0)
	if leaf {
		f = 2
	}
	var n []byte
	if len(path)%2 == 1 {
		n = append([]byte{f + 1}, path...)
	} else {
		n = append([]byte{f, 0}, path...)
	}
	o := make([]byte, len(n)/2)
	for i := range o {
		o[i] = n[2*i]<<4 | n[2*i+1]
	}
	return o
}
func encNode(n *node) []byte {
	switch n.kind {
	case 1:
		return encList(encStr(hp(n.path, true)), encStr(n.val))
	case 2:
		return encList(encStr(hp(n.path, false)), ref(n.child))
	}
	parts := make([][]byte, 17)
	for i := 0; i < 16; i++ {
		if n.children[i] == nil {
			parts[i] = []byte{0x80}
		} else {
			parts[i] = ref(n.children[i])
		}
	}
	parts[16] = encStr(n.val)
	return encList(parts...)
}
func ref(n *node) []byte {
	e := encNode(n)
	if len(e) < 32 {
		return e
	}
	return encStr(keccak(e))
}
func receiptsRoot(rcs []interface{}) string {
	var root *node
	for i, r0 := range rcs {
		r := r0.(M)
		status := []byte{}
		if s, ok := str(r, "status"); ok {
			status = qty(s)
		} else if s, ok := str(r, "root"); ok {
			status = hx(s)
		}
		var logs [][]byte
		for _, l0 := range r["logs"].([]interface{}) {
			l := l0.(M)
			var topics [][]byte
			for _, t := range l["topics"].([]interface{}) {
				topics = append(topics, encStr(hx(t.(string))))
			}
			logs = append(logs, encList(encStr(hx(l["address"].(string))), encList(topics...), encStr(hx(l["data"].(string)))))
		}
		body := encList(encStr(status), encStr(qty(r["cumulativeGasUsed"].(string))), encStr(hx(r["logsBloom"].(string))), encList(logs...))
		if t, ok := str(r, "type"); ok && len(qty(t)) > 0 {
			body = append(qty(t), body...)
		}
		root = insert(root, nib(encStr(big.NewInt(int64(i)).Bytes())), body)
	}
	if root == nil {
		return "0x" + hex.EncodeToString(keccak([]byte{0x80}))
	}
	return "0x" + hex.EncodeToString(keccak(encNode(root)))
}

func load(p string) interface{} {
	b, err := os.ReadFile(p)
	if err != nil {
		return nil
	}
	var v interface{}
	if json.Unmarshal(b, &v) != nil {
		return nil
	}
	return v
}
func out(m M) { b, _ := json.Marshal(m); fmt.Println(string(b)) }

func proofCheck(label string, stateRoot string, addr string, pr M, expect map[string]string) {
	acct, err := walk(hx(stateRoot), hx(addr), pr["accountProof"].([]interface{}))
	if err != nil || acct == nil {
		out(M{"check": label, "ok": false, "error": fmt.Sprint(err)})
		return
	}
	a, _ := dec(acct)
	sroot := a.list[2].str
	ok := true
	vals := M{}
	for _, sp0 := range pr["storageProof"].([]interface{}) {
		sp := sp0.(M)
		key := hx(sp["key"].(string))
		k32 := make([]byte, 32)
		copy(k32[32-len(key):], key)
		v, err := walk(sroot, k32, sp["proof"].([]interface{}))
		if err != nil {
			ok = false
			continue
		}
		val := new(big.Int)
		if v != nil {
			d, _ := dec(v)
			val.SetBytes(d.str)
		}
		ks := "0x" + hex.EncodeToString(k32)
		vals[ks] = "0x" + val.Text(16)
		if e, has := expect[ks]; has && new(big.Int).SetBytes(hx(e)).Cmp(val) != 0 {
			ok = false
		}
	}
	out(M{"check": label, "ok": ok, "storageRoot": "0x" + hex.EncodeToString(sroot), "slots": len(vals), "values": vals})
}

func main() {
	raw := os.Args[1]
	// vectors for the hash itself: the empty string and "abc" (values fixed by the Keccak submission and used throughout Ethereum)
	out(M{"check": "keccak256 known answers", "ok": hex.EncodeToString(keccak(nil)) == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470" &&
		hex.EncodeToString(keccak([]byte("abc"))) == "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"})
	for _, cid := range []string{"42161", "4663", "99901"} {
		ru, _ := load(filepath.Join(raw, "rollup-"+cid+".json")).(M)
		as, _ := load(filepath.Join(raw, "assertion-"+cid+".json")).(M)
		if ru == nil || as == nil {
			continue
		}
		ph := ru["header"].(M)
		out(M{"check": cid + " parent header hash", "ok": headerHash(ph) == ph["hash"].(string), "block": ph["number"]})
		// rollup storage proof
		if rs, _ := load(filepath.Join(raw, "rollup-slots-"+cid+".json")).(M); rs != nil {
			views := ru["views"].(M)
			exp := map[string]string{fmt.Sprintf("0x%064x", 116): views["latestConfirmed()"].(string), fmt.Sprintf("0x%064x", 104): views["wasmModuleRoot()"].(string)}
			proofCheck(cid+" rollup slots 104 and 116 against parent state root", ph["stateRoot"].(string), ru["rollup"].(string), rs["proofRaw"].(M), exp)
		} else {
			out(M{"check": cid + " rollup slots against parent state root", "ok": false, "note": "no proof file: the parent chain serves no eth_getProof"})
		}
		// assertion hash
		lg := as["createdLog"].(M)
		d := hx(lg["data"].(string))
		topics := lg["topics"].([]interface{})
		parent := hx(topics[2].(string))
		after := d[13*32 : 19*32]
		ah := keccak(append(append(append([]byte{}, parent...), keccak(after)...), d[19*32:20*32]...))
		out(M{"check": cid + " assertion hash from AssertionCreated parts", "ok": "0x"+hex.EncodeToString(ah) == strings.ToLower(as["latestConfirmed"].(string)), "blockHash": "0x" + hex.EncodeToString(after[:32])})
		// parent receipts
		for _, w := range []string{"created", "confirmed"} {
			pr, _ := load(filepath.Join(raw, "parent-receipts-"+cid+"-"+w+".json")).(M)
			if pr == nil {
				continue
			}
			h := pr["header"].(M)
			want := as[w+"Log"].(M)
			found := false
			for _, r0 := range pr["receipts"].([]interface{}) {
				for _, l0 := range r0.(M)["logs"].([]interface{}) {
					l := l0.(M)
					if l["data"] == want["data"] && fmt.Sprint(l["topics"]) == fmt.Sprint(want["topics"]) && strings.EqualFold(l["address"].(string), want["address"].(string)) {
						found = true
					}
				}
			}
			out(M{"check": cid + " parent block of the " + w + " log", "ok": headerHash(h) == h["hash"].(string) && receiptsRoot(pr["receipts"].([]interface{})) == h["receiptsRoot"].(string) && found,
				"block": h["number"], "logFound": found})
		}
		// L2 header chain
		hs, _ := load(filepath.Join(raw, "l2tie-"+cid+"-headers.json")).([]interface{})
		okc := len(hs) > 0
		for i, h0 := range hs {
			h := h0.(M)
			if headerHash(h) != h["hash"].(string) {
				okc = false
			}
			if i > 0 && h["parentHash"].(string) != hs[i-1].(M)["hash"].(string) {
				okc = false
			}
		}
		top := hs[len(hs)-1].(M)
		okc = okc && strings.EqualFold(top["hash"].(string), "0x"+hex.EncodeToString(after[:32])) && strings.EqualFold(top["extraData"].(string), "0x"+hex.EncodeToString(after[32:64]))
		out(M{"check": cid + " L2 header chain from the swap block to the confirmed block, send root in extraData", "ok": okc, "headers": len(hs), "top": top["number"]})
		rc, _ := load(filepath.Join(raw, "l2tie-"+cid+"-receipts.json")).([]interface{})
		h0 := hs[0].(M)
		out(M{"check": cid + " L2 receipts root of the swap block", "ok": receiptsRoot(rc) == h0["receiptsRoot"].(string), "receipts": len(rc)})
		tie := load(filepath.Join(raw, "l2tie-"+cid+".json")).(M)
		pm := tie["swapLog"].(M)["address"].(string)
		for _, nm := range []string{"proofAtSwapBlock", "proofAtConfirmedBlock"} {
			pr, _ := load(filepath.Join(raw, "l2tie-"+cid+"-"+nm+".json")).(M)
			if pr == nil {
				out(M{"check": cid + " PoolManager " + nm, "ok": false, "note": "no proof file: the endpoint keeps no state at that block"})
				continue
			}
			hd := h0
			if nm == "proofAtConfirmedBlock" {
				hd = top
			}
			exp := map[string]string{}
			if v, ok := tie[nm].(M)["values"].(M); ok {
				for k, x := range v {
					exp[k] = x.(string)
				}
			}
			proofCheck(cid+" PoolManager "+nm, hd["stateRoot"].(string), pm, pr, exp)
		}
	}
}
