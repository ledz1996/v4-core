// gotrie: recompute a receipts root, a logs bloom and a block hash from JSON served by a node.
// Written in cycle 40 by the hyperevm verifier from the Yellow Paper (appendices B, C, D),
// EIP-2718 and EIP-658. Standard library only: own Keccak-f[1600], own RLP, own trie root.
// Input: a file of JSON lines, each {"tag":..., "header":{...}, "receipts":[...]}.
// Output: one JSON line per input line.
package main

import (
	"bufio"
	"bytes"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/big"
	"os"
	"sort"
	"strings"
)

// ---- Keccak-256 (legacy padding 0x01) ----
var rc = [24]uint64{0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A, 0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008}
var rotc = [24]uint{1, 3, 6, 10, 15, 21, 28, 36, 45, 55, 2, 14, 27, 41, 56, 8, 25, 43, 62, 18, 39, 61, 20, 44}
var piln = [24]int{10, 7, 11, 17, 18, 3, 5, 16, 8, 21, 24, 4, 15, 23, 19, 13, 12, 2, 20, 14, 22, 9, 6, 1}

func keccakF(st *[25]uint64) {
	var bc [5]uint64
	for r := 0; r < 24; r++ {
		for i := 0; i < 5; i++ {
			bc[i] = st[i] ^ st[i+5] ^ st[i+10] ^ st[i+15] ^ st[i+20]
		}
		for i := 0; i < 5; i++ {
			t := bc[(i+4)%5] ^ (bc[(i+1)%5]<<1 | bc[(i+1)%5]>>63)
			for j := 0; j < 25; j += 5 {
				st[j+i] ^= t
			}
		}
		t := st[1]
		for i := 0; i < 24; i++ {
			j := piln[i]
			b := st[j]
			st[j] = t<<rotc[i] | t>>(64-rotc[i])
			t = b
		}
		for j := 0; j < 25; j += 5 {
			for i := 0; i < 5; i++ {
				bc[i] = st[j+i]
			}
			for i := 0; i < 5; i++ {
				st[j+i] ^= (^bc[(i+1)%5]) & bc[(i+2)%5]
			}
		}
		st[0] ^= rc[r]
	}
}

func keccak(in []byte) []byte {
	const rate = 136
	var st [25]uint64
	buf := append([]byte{}, in...)
	buf = append(buf, 0x01)
	for len(buf)%rate != 0 {
		buf = append(buf, 0)
	}
	buf[len(buf)-1] |= 0x80
	for off := 0; off < len(buf); off += rate {
		for i := 0; i < rate/8; i++ {
			var w uint64
			for k := 0; k < 8; k++ {
				w |= uint64(buf[off+8*i+k]) << (8 * uint(k))
			}
			st[i] ^= w
		}
		keccakF(&st)
	}
	out := make([]byte, 32)
	for i := 0; i < 4; i++ {
		for k := 0; k < 8; k++ {
			out[8*i+k] = byte(st[i] >> (8 * uint(k)))
		}
	}
	return out
}

// ---- RLP ----
func rlpLen(n int, off byte) []byte {
	if n < 56 {
		return []byte{off + byte(n)}
	}
	var b []byte
	for x := n; x > 0; x >>= 8 {
		b = append([]byte{byte(x)}, b...)
	}
	return append([]byte{off + 55 + byte(len(b))}, b...)
}
func rlpBytes(b []byte) []byte {
	if len(b) == 1 && b[0] < 0x80 {
		return []byte{b[0]}
	}
	return append(rlpLen(len(b), 0x80), b...)
}
func rlpList(items ...[]byte) []byte {
	var body []byte
	for _, it := range items {
		body = append(body, it...)
	}
	return append(rlpLen(len(body), 0xc0), body...)
}
func rlpUint(x *big.Int) []byte { return rlpBytes(x.Bytes()) }

// ---- hex helpers ----
func unhex(s string) []byte {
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
func qty(s string) *big.Int {
	x, ok := new(big.Int).SetString(strings.TrimPrefix(s, "0x"), 16)
	if !ok {
		panic("bad quantity " + s)
	}
	return x
}

// ---- Patricia trie root over (key, value) pairs; Yellow Paper appendix D ----
type kv struct {
	k []byte // nibbles
	v []byte
}

func hp(nib []byte, leaf bool) []byte {
	var flag byte
	if leaf {
		flag = 2
	}
	var out []byte
	if len(nib)%2 == 1 {
		out = append(out, (flag+1)<<4|nib[0])
		nib = nib[1:]
	} else {
		out = append(out, flag<<4)
	}
	for i := 0; i < len(nib); i += 2 {
		out = append(out, nib[i]<<4|nib[i+1])
	}
	return out
}

// node returns the RLP of the node for the pairs, all sharing the first `depth` nibbles.
func node(p []kv, depth int) []byte {
	if len(p) == 0 {
		return []byte{0x80}
	}
	if len(p) == 1 {
		return rlpList(rlpBytes(hp(p[0].k[depth:], true)), rlpBytes(p[0].v))
	}
	// common prefix beyond depth
	cp := len(p[0].k)
	for _, e := range p[1:] {
		n := depth
		for n < cp && n < len(e.k) && e.k[n] == p[0].k[n] {
			n++
		}
		cp = n
	}
	if cp > depth {
		return rlpList(rlpBytes(hp(p[0].k[depth:cp], false)), ref(p, cp))
	}
	items := make([][]byte, 17)
	var val []byte
	for i := 0; i < 16; i++ {
		var sub []kv
		for _, e := range p {
			if len(e.k) > depth && e.k[depth] == byte(i) {
				sub = append(sub, e)
			}
		}
		if len(sub) == 0 {
			items[i] = []byte{0x80}
		} else {
			items[i] = ref(sub, depth+1)
		}
	}
	for _, e := range p {
		if len(e.k) == depth {
			val = e.v
		}
	}
	items[16] = rlpBytes(val)
	return rlpList(items...)
}
func ref(p []kv, depth int) []byte {
	n := node(p, depth)
	if len(n) < 32 {
		return n
	}
	return rlpBytes(keccak(n))
}
func trieRoot(pairs []kv) []byte {
	sort.Slice(pairs, func(i, j int) bool { return bytes.Compare(pairs[i].k, pairs[j].k) < 0 })
	return keccak(node(pairs, 0))
}
func toNib(b []byte) []byte {
	out := make([]byte, 0, 2*len(b))
	for _, x := range b {
		out = append(out, x>>4, x&15)
	}
	return out
}

// ---- receipts ----
type logT struct {
	Address string   `json:"address"`
	Topics  []string `json:"topics"`
	Data    string   `json:"data"`
}
type receiptT struct {
	Type              string `json:"type"`
	Status            string `json:"status"`
	Root              string `json:"root"`
	CumulativeGasUsed string `json:"cumulativeGasUsed"`
	LogsBloom         string `json:"logsBloom"`
	Logs              []logT `json:"logs"`
	TransactionIndex  string `json:"transactionIndex"`
}

func bloomAdd(bl []byte, item []byte) {
	h := keccak(item)
	for i := 0; i < 6; i += 2 {
		bit := (uint(h[i])<<8 | uint(h[i+1])) & 2047
		bl[256-1-bit/8] |= 1 << (bit % 8)
	}
}
func bloomOf(logs []logT) []byte {
	bl := make([]byte, 256)
	for _, l := range logs {
		bloomAdd(bl, unhex(l.Address))
		for _, t := range l.Topics {
			bloomAdd(bl, unhex(t))
		}
	}
	return bl
}

// encodeReceipt builds the consensus encoding. The bloom is recomputed from the logs; the served bloom is only compared.
func encodeReceipt(r receiptT) (enc []byte, bloom []byte, bloomServedEqual bool) {
	var logs [][]byte
	for _, l := range r.Logs {
		var ts [][]byte
		for _, t := range l.Topics {
			ts = append(ts, rlpBytes(unhex(t)))
		}
		logs = append(logs, rlpList(rlpBytes(unhex(l.Address)), rlpList(ts...), rlpBytes(unhex(l.Data))))
	}
	bloom = bloomOf(r.Logs)
	bloomServedEqual = r.LogsBloom == "" || bytes.Equal(bloom, unhex(r.LogsBloom))
	var first []byte
	if r.Status != "" {
		first = rlpUint(qty(r.Status))
	} else {
		first = rlpBytes(unhex(r.Root))
	}
	body := rlpList(first, rlpUint(qty(r.CumulativeGasUsed)), rlpBytes(bloom), rlpList(logs...))
	ty := qty(r.Type)
	if ty.Sign() != 0 {
		body = append([]byte{byte(ty.Uint64())}, body...)
	}
	return body, bloom, bloomServedEqual
}

func receiptsRoot(rs []receiptT) (root []byte, blockBloom []byte, bloomsOK bool) {
	blockBloom = make([]byte, 256)
	bloomsOK = true
	var pairs []kv
	for i, r := range rs {
		enc, bl, ok := encodeReceipt(r)
		if !ok {
			bloomsOK = false
		}
		for j := range bl {
			blockBloom[j] |= bl[j]
		}
		pairs = append(pairs, kv{toNib(rlpUint(big.NewInt(int64(i)))), enc})
	}
	return trieRoot(pairs), blockBloom, bloomsOK
}

// ---- header ----
func headerHash(h map[string]interface{}) []byte {
	s := func(k string) string { v, _ := h[k].(string); return v }
	items := [][]byte{
		rlpBytes(unhex(s("parentHash"))), rlpBytes(unhex(s("sha3Uncles"))), rlpBytes(unhex(s("miner"))),
		rlpBytes(unhex(s("stateRoot"))), rlpBytes(unhex(s("transactionsRoot"))), rlpBytes(unhex(s("receiptsRoot"))),
		rlpBytes(unhex(s("logsBloom"))), rlpUint(qty(s("difficulty"))), rlpUint(qty(s("number"))),
		rlpUint(qty(s("gasLimit"))), rlpUint(qty(s("gasUsed"))), rlpUint(qty(s("timestamp"))),
		rlpBytes(unhex(s("extraData"))), rlpBytes(unhex(s("mixHash"))), rlpBytes(unhex(s("nonce"))),
	}
	if s("baseFeePerGas") != "" {
		items = append(items, rlpUint(qty(s("baseFeePerGas"))))
	}
	if s("withdrawalsRoot") != "" {
		items = append(items, rlpBytes(unhex(s("withdrawalsRoot"))))
	}
	if s("blobGasUsed") != "" {
		items = append(items, rlpUint(qty(s("blobGasUsed"))), rlpUint(qty(s("excessBlobGas"))))
	}
	if s("parentBeaconBlockRoot") != "" {
		items = append(items, rlpBytes(unhex(s("parentBeaconBlockRoot"))))
	}
	if s("requestsHash") != "" {
		items = append(items, rlpBytes(unhex(s("requestsHash"))))
	}
	return keccak(rlpList(items...))
}

type inT struct {
	Tag      string                 `json:"tag"`
	Header   map[string]interface{} `json:"header"`
	Receipts []receiptT             `json:"receipts"`
}

func main() {
	if len(os.Args) > 1 && os.Args[1] == "kat" {
		// published Keccak-256 answers: empty string and "abc"; and the root of the empty trie
		fmt.Println(hex.EncodeToString(keccak(nil)))
		fmt.Println(hex.EncodeToString(keccak([]byte("abc"))))
		fmt.Println(hex.EncodeToString(trieRoot(nil)))
		fmt.Println(hex.EncodeToString(keccak(bytes.Repeat([]byte{0xa3}, 200))))
		return
	}
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<30)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for sc.Scan() {
		var in inT
		if err := json.Unmarshal(sc.Bytes(), &in); err != nil {
			panic(err)
		}
		root, bl, ok := receiptsRoot(in.Receipts)
		hh := headerHash(in.Header)
		hs := func(k string) string { v, _ := in.Header[k].(string); return v }
		out := map[string]interface{}{
			"tag":            in.Tag,
			"n":              len(in.Receipts),
			"root":           "0x" + hex.EncodeToString(root),
			"rootEqual":      "0x"+hex.EncodeToString(root) == hs("receiptsRoot"),
			"hash":           "0x" + hex.EncodeToString(hh),
			"hashEqual":      "0x"+hex.EncodeToString(hh) == hs("hash"),
			"bloomEqual":     "0x"+hex.EncodeToString(bl) == hs("logsBloom"),
			"servedBloomsOK": ok,
		}
		b, _ := json.Marshal(out)
		w.Write(b)
		w.WriteByte('\n')
	}
}
