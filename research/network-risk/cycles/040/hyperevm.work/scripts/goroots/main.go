// Second implementation of the receipts root, written for cycle 40 in Go with the standard library only.
// It shares no code with scripts/roots.py or scripts/keccak.py: its own Keccak-f[1600], its own RLP, and a
// recursive trie builder over sorted keys (roots.py inserts keys one at a time into a node tree).
package main

import (
	"compress/gzip"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/big"
	"math/bits"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

var rc = [24]uint64{0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A, 0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008}
var rotc = [24]int{1, 3, 6, 10, 15, 21, 28, 36, 45, 55, 2, 14, 27, 41, 56, 8, 25, 43, 62, 18, 39, 61, 20, 44}
var piln = [24]int{10, 7, 11, 17, 18, 3, 5, 16, 8, 21, 24, 4, 15, 23, 19, 13, 12, 2, 20, 14, 22, 9, 6, 1}

func keccakf(s *[25]uint64) {
	var bc [5]uint64
	for r := 0; r < 24; r++ {
		for i := 0; i < 5; i++ {
			bc[i] = s[i] ^ s[i+5] ^ s[i+10] ^ s[i+15] ^ s[i+20]
		}
		for i := 0; i < 5; i++ {
			t := bc[(i+4)%5] ^ bits.RotateLeft64(bc[(i+1)%5], 1)
			for j := 0; j < 25; j += 5 {
				s[j+i] ^= t
			}
		}
		t := s[1]
		for i := 0; i < 24; i++ {
			j := piln[i]
			b := s[j]
			s[j] = bits.RotateLeft64(t, rotc[i])
			t = b
		}
		for j := 0; j < 25; j += 5 {
			for i := 0; i < 5; i++ {
				bc[i] = s[j+i]
			}
			for i := 0; i < 5; i++ {
				s[j+i] ^= (^bc[(i+1)%5]) & bc[(i+2)%5]
			}
		}
		s[0] ^= rc[r]
	}
}

func keccak(data []byte) []byte {
	var s [25]uint64
	const rate = 136
	buf := append([]byte{}, data...)
	buf = append(buf, 0x01)
	for len(buf)%rate != 0 {
		buf = append(buf, 0)
	}
	buf[len(buf)-1] |= 0x80
	for off := 0; off < len(buf); off += rate {
		for i := 0; i < rate/8; i++ {
			var v uint64
			for k := 7; k >= 0; k-- {
				v = v<<8 | uint64(buf[off+8*i+k])
			}
			s[i] ^= v
		}
		keccakf(&s)
	}
	out := make([]byte, 32)
	for i := 0; i < 4; i++ {
		for k := 0; k < 8; k++ {
			out[8*i+k] = byte(s[i] >> (8 * uint(k)))
		}
	}
	return out
}

func encLen(n int, off byte) []byte {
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
		return b
	}
	return append(encLen(len(b), 0x80), b...)
}
func rlpList(items ...[]byte) []byte {
	var body []byte
	for _, it := range items {
		body = append(body, it...)
	}
	return append(encLen(len(body), 0xc0), body...)
}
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
func numBytes(s string) []byte {
	n := new(big.Int)
	n.SetString(strings.TrimPrefix(s, "0x"), 16)
	return n.Bytes()
}

type kv struct {
	k []byte // nibbles
	v []byte
}

func compact(nibs []byte, leaf bool) []byte {
	flag := byte(0)
	if leaf {
		flag = 2
	}
	var out []byte
	if len(nibs)%2 == 1 {
		out = append(out, (flag+1)<<4|nibs[0])
		nibs = nibs[1:]
	} else {
		out = append(out, flag<<4)
	}
	for i := 0; i < len(nibs); i += 2 {
		out = append(out, nibs[i]<<4|nibs[i+1])
	}
	return out
}

// node returns the RLP encoding of the subtrie holding items (sorted, all sharing the first depth nibbles)
func node(items []kv, depth int) []byte {
	if len(items) == 0 {
		return []byte{0x80}
	}
	if len(items) == 1 {
		return rlpList(rlpBytes(compact(items[0].k[depth:], true)), rlpBytes(items[0].v))
	}
	// common prefix beyond depth
	first, last := items[0].k, items[len(items)-1].k
	c := depth
	for c < len(first) && c < len(last) && first[c] == last[c] {
		c++
	}
	if c > depth {
		return rlpList(rlpBytes(compact(first[depth:c], false)), ref(node(items, c)))
	}
	parts := make([][]byte, 17)
	for i := range parts {
		parts[i] = []byte{0x80}
	}
	i := 0
	if len(items[0].k) == depth {
		parts[16] = rlpBytes(items[0].v)
		i = 1
	}
	for i < len(items) {
		n := items[i].k[depth]
		j := i
		for j < len(items) && items[j].k[depth] == n {
			j++
		}
		parts[n] = ref(node(items[i:j], depth+1))
		i = j
	}
	return rlpList(parts...)
}
func ref(enc []byte) []byte {
	if len(enc) < 32 {
		return enc
	}
	return rlpBytes(keccak(enc))
}

type Log struct {
	Address string   `json:"address"`
	Topics  []string `json:"topics"`
	Data    string   `json:"data"`
}
type Receipt struct {
	Type              string `json:"type"`
	Status            string `json:"status"`
	CumulativeGasUsed string `json:"cumulativeGasUsed"`
	Logs              []Log  `json:"logs"`
}
type File struct {
	Block struct {
		Number       string `json:"number"`
		ReceiptsRoot string `json:"receiptsRoot"`
		LogsBloom    string `json:"logsBloom"`
	} `json:"block"`
	Receipts []Receipt `json:"receipts"`
}

func bloomAdd(bl []byte, item []byte) {
	h := keccak(item)
	for _, i := range []int{0, 2, 4} {
		bit := (uint(h[i])<<8 | uint(h[i+1])) & 2047
		bl[255-bit/8] |= 1 << (bit % 8)
	}
}

func main() {
	dir := os.Args[1]
	files, _ := filepath.Glob(filepath.Join(dir, "*.json.gz"))
	okRoot, okBloom, n, nrec := 0, 0, 0, 0
	out := map[string]string{}
	for _, fn := range files {
		f, err := os.Open(fn)
		if err != nil {
			panic(err)
		}
		gz, _ := gzip.NewReader(f)
		var d File
		if err := json.NewDecoder(gz).Decode(&d); err != nil {
			panic(err)
		}
		f.Close()
		var items []kv
		idx := 0
		blockBloom := make([]byte, 256)
		for _, r := range d.Receipts {
			if len(numBytes(r.CumulativeGasUsed)) == 0 {
				continue
			}
			bl := make([]byte, 256)
			var logs [][]byte
			for _, l := range r.Logs {
				bloomAdd(bl, unhex(l.Address))
				var ts [][]byte
				for _, t := range l.Topics {
					bloomAdd(bl, unhex(t))
					ts = append(ts, rlpBytes(unhex(t)))
				}
				logs = append(logs, rlpList(rlpBytes(unhex(l.Address)), rlpList(ts...), rlpBytes(unhex(l.Data))))
			}
			for i := range bl {
				blockBloom[i] |= bl[i]
			}
			body := rlpList(rlpBytes(numBytes(r.Status)), rlpBytes(numBytes(r.CumulativeGasUsed)), rlpBytes(bl), rlpList(logs...))
			ty := numBytes(r.Type)
			if len(ty) > 0 {
				body = append([]byte{ty[0]}, body...)
			}
			key := rlpBytes(big.NewInt(int64(idx)).Bytes())
			var nibs []byte
			for _, b := range key {
				nibs = append(nibs, b>>4, b&15)
			}
			items = append(items, kv{nibs, body})
			idx++
		}
		nrec += idx
		sort.Slice(items, func(a, b int) bool { return string(items[a].k) < string(items[b].k) })
		root := keccak(node(items, 0))
		n++
		got := "0x" + hex.EncodeToString(root)
		if got == d.Block.ReceiptsRoot {
			okRoot++
		}
		if "0x"+hex.EncodeToString(blockBloom) == d.Block.LogsBloom {
			okBloom++
		}
		num := new(big.Int)
		num.SetString(strings.TrimPrefix(d.Block.Number, "0x"), 16)
		out[num.String()] = got
	}
	fmt.Printf("{\"blocks\": %d, \"receipts\": %d, \"rootOk\": %d, \"bloomOk\": %d}\n", n, nrec, okRoot, okBloom)
	if len(os.Args) > 2 {
		b, _ := json.Marshal(out)
		os.WriteFile(os.Args[2], b, 0644)
	}
}
