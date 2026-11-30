// Merkle Patricia proof and header hash verifier of the cycle 40 verifier. Standard library only.
// Its Keccak-256 is written here from FIPS 202 (rate 136, padding 0x01) and tested against the
// well known digests of "" and "abc"; it shares nothing with tools/opdiff/evm.py.
package main

import (
	"bytes"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/big"
	"math/bits"
	"os"
	"strings"
)

var rc = [24]uint64{0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A, 0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008}
var rotc = [24]int{1, 3, 6, 10, 15, 21, 28, 36, 45, 55, 2, 14, 27, 41, 56, 8, 25, 43, 62, 18, 39, 61, 20, 44}
var piln = [24]int{10, 7, 11, 17, 18, 3, 5, 16, 8, 21, 24, 4, 15, 23, 19, 13, 12, 2, 20, 14, 22, 9, 6, 1}

func keccakF(st *[25]uint64) {
	var bc [5]uint64
	for r := 0; r < 24; r++ {
		for i := 0; i < 5; i++ {
			bc[i] = st[i] ^ st[i+5] ^ st[i+10] ^ st[i+15] ^ st[i+20]
		}
		for i := 0; i < 5; i++ {
			t := bc[(i+4)%5] ^ bits.RotateLeft64(bc[(i+1)%5], 1)
			for j := 0; j < 25; j += 5 {
				st[j+i] ^= t
			}
		}
		t := st[1]
		for i := 0; i < 24; i++ {
			j := piln[i]
			bc[0] = st[j]
			st[j] = bits.RotateLeft64(t, rotc[i])
			t = bc[0]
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
	var st [25]uint64
	const rate = 136
	buf := append([]byte{}, in...)
	buf = append(buf, 0x01)
	for len(buf)%rate != 0 {
		buf = append(buf, 0)
	}
	buf[len(buf)-1] |= 0x80
	for off := 0; off < len(buf); off += rate {
		for i := 0; i < rate/8; i++ {
			var v uint64
			for k := 0; k < 8; k++ {
				v |= uint64(buf[off+i*8+k]) << (8 * uint(k))
			}
			st[i] ^= v
		}
		keccakF(&st)
	}
	out := make([]byte, 32)
	for i := 0; i < 4; i++ {
		for k := 0; k < 8; k++ {
			out[i*8+k] = byte(st[i] >> (8 * uint(k)))
		}
	}
	return out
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

// ---- RLP ----
type item struct {
	isList bool
	data   []byte
	list   []item
}

func rlpDecode(b []byte) (item, []byte) {
	if len(b) == 0 {
		panic("empty rlp")
	}
	x := b[0]
	switch {
	case x < 0x80:
		return item{data: b[:1]}, b[1:]
	case x < 0xb8:
		n := int(x - 0x80)
		return item{data: b[1 : 1+n]}, b[1+n:]
	case x < 0xc0:
		ll := int(x - 0xb7)
		n := int(new(big.Int).SetBytes(b[1 : 1+ll]).Int64())
		return item{data: b[1+ll : 1+ll+n]}, b[1+ll+n:]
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
	it := item{isList: true}
	for len(body) > 0 {
		var c item
		c, body = rlpDecode(body)
		it.list = append(it.list, c)
	}
	return it, rest
}

func rlpEncBytes(b []byte) []byte {
	if len(b) == 1 && b[0] < 0x80 {
		return b
	}
	return append(rlpLen(len(b), 0x80), b...)
}
func rlpLen(n int, off byte) []byte {
	if n < 56 {
		return []byte{off + byte(n)}
	}
	l := new(big.Int).SetInt64(int64(n)).Bytes()
	return append([]byte{off + 55 + byte(len(l))}, l...)
}
func rlpEncList(items [][]byte) []byte {
	var body []byte
	for _, i := range items {
		body = append(body, i...)
	}
	return append(rlpLen(len(body), 0xc0), body...)
}

func nibbles(b []byte) []byte {
	out := make([]byte, 0, 2*len(b))
	for _, x := range b {
		out = append(out, x>>4, x&15)
	}
	return out
}

// verifyProof walks the proof for keccak(key) from root. Returns the value bytes (nil if absent).
func verifyProof(root []byte, key []byte, proof []string) ([]byte, error) {
	path := nibbles(keccak(key))
	want := root
	pos := 0
	for depth, p := range proof {
		raw := hx(p)
		if len(raw) >= 32 || depth == 0 {
			if !bytes.Equal(keccak(raw), want) {
				return nil, fmt.Errorf("node %d hash mismatch", depth)
			}
		} else if !bytes.Equal(raw, want) {
			return nil, fmt.Errorf("embedded node %d mismatch", depth)
		}
		it, _ := rlpDecode(raw)
		if !it.isList {
			return nil, fmt.Errorf("node %d not a list", depth)
		}
		switch len(it.list) {
		case 17:
			if pos == len(path) {
				return it.list[16].data, nil
			}
			child := it.list[path[pos]]
			pos++
			if child.isList {
				return nil, fmt.Errorf("embedded child not supported at %d", depth)
			}
			if len(child.data) == 0 {
				if depth != len(proof)-1 {
					return nil, fmt.Errorf("empty child before end")
				}
				return nil, nil
			}
			want = child.data
		case 2:
			n := nibbles(it.list[0].data)
			flag := n[0]
			var pn []byte
			if flag&1 == 1 {
				pn = n[1:]
			} else {
				pn = n[2:]
			}
			leaf := flag&2 != 0
			if len(path)-pos < len(pn) || !bytes.Equal(path[pos:pos+len(pn)], pn) {
				if depth != len(proof)-1 {
					return nil, fmt.Errorf("path diverges before end")
				}
				return nil, nil // proof of absence
			}
			pos += len(pn)
			if leaf {
				if pos != len(path) {
					return nil, fmt.Errorf("leaf path short")
				}
				return it.list[1].data, nil
			}
			if it.list[1].isList {
				return nil, fmt.Errorf("embedded ext child")
			}
			want = it.list[1].data
		default:
			return nil, fmt.Errorf("bad node arity %d", len(it.list))
		}
	}
	return nil, fmt.Errorf("proof ended without a terminal node")
}

type storageProof struct {
	Key   string   `json:"key"`
	Value string   `json:"value"`
	Proof []string `json:"proof"`
}
type proofResult struct {
	Address      string         `json:"address"`
	AccountProof []string       `json:"accountProof"`
	StorageHash  string         `json:"storageHash"`
	CodeHash     string         `json:"codeHash"`
	Nonce        string         `json:"nonce"`
	Balance      string         `json:"balance"`
	StorageProof []storageProof `json:"storageProof"`
}
type input struct {
	Header map[string]interface{} `json:"header"`
	Proof  proofResult            `json:"proof"`
	Fields []string               `json:"headerFieldOrder"`
}

func quantity(s string) []byte { // hex quantity -> minimal big-endian bytes
	b := hx(s)
	for len(b) > 0 && b[0] == 0 {
		b = b[1:]
	}
	return b
}

func main() {
	if len(os.Args) > 1 && os.Args[1] == "selftest" {
		a := hex.EncodeToString(keccak(nil))
		b := hex.EncodeToString(keccak([]byte("abc")))
		c := hex.EncodeToString(keccak([]byte("Donate(bytes32,address,uint256,uint256)")))
		d := hex.EncodeToString(keccak(bytes.Repeat([]byte{0xa3}, 200)))
		fmt.Println(a == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470", b == "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45", c, d)
		return
	}
	if len(os.Args) > 2 && os.Args[1] == "keccak" {
		fmt.Println("0x" + hex.EncodeToString(keccak(hx(os.Args[2]))))
		return
	}
	var in input
	if err := json.NewDecoder(os.Stdin).Decode(&in); err != nil {
		panic(err)
	}
	out := map[string]interface{}{}
	// header hash: fields in the order given, quantities minimal, the rest as bytes
	quant := map[string]bool{"difficulty": true, "number": true, "gasLimit": true, "gasUsed": true, "timestamp": true, "baseFeePerGas": true, "blobGasUsed": true, "excessBlobGas": true}
	var enc [][]byte
	for _, f := range in.Fields {
		v, ok := in.Header[f].(string)
		if !ok {
			panic("missing header field " + f)
		}
		if quant[f] {
			enc = append(enc, rlpEncBytes(quantity(v)))
		} else {
			enc = append(enc, rlpEncBytes(hx(v)))
		}
	}
	hh := "0x" + hex.EncodeToString(keccak(rlpEncList(enc)))
	out["recomputedHeaderHash"] = hh
	out["headerHashMatches"] = hh == in.Header["hash"].(string)
	root := hx(in.Header["stateRoot"].(string))
	acct, err := verifyProof(root, hx(in.Proof.Address), in.Proof.AccountProof)
	if err != nil || acct == nil {
		out["accountProof"] = fmt.Sprint("FAILED ", err)
		json.NewEncoder(os.Stdout).Encode(out)
		os.Exit(1)
	}
	ai, _ := rlpDecode(acct)
	storageRoot := ai.list[2].data
	out["accountProof"] = "ok"
	out["storageRootFromProof"] = "0x" + hex.EncodeToString(storageRoot)
	out["codeHashFromProof"] = "0x" + hex.EncodeToString(ai.list[3].data)
	slots := map[string]string{}
	okAll := true
	for _, sp := range in.Proof.StorageProof {
		key := hx(sp.Key)
		k32 := make([]byte, 32)
		copy(k32[32-len(key):], key)
		v, err := verifyProof(storageRoot, k32, sp.Proof)
		if err != nil {
			slots[sp.Key] = "FAILED " + err.Error()
			okAll = false
			continue
		}
		val := new(big.Int)
		if v != nil {
			vi, _ := rlpDecode(v)
			val.SetBytes(vi.data)
		}
		slots[sp.Key] = val.String()
	}
	out["slots"] = slots
	out["allProofsConnect"] = okAll
	e := json.NewEncoder(os.Stdout)
	e.Encode(out)
	if !okAll {
		os.Exit(1)
	}
}
