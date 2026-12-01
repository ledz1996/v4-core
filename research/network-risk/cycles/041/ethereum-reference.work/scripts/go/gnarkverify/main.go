// gnarkverify: FastAggregateVerify of the Ethereum BLS scheme with gnark-crypto, as a second
// implementation next to scripts/bls381.py. Reads a JSON array of jobs
// {"pubkeys": ["0x.."], "message": "0x..", "signature": "0x.."} and prints a JSON array of booleans.
package main

import (
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"strings"

	bls12381 "github.com/consensys/gnark-crypto/ecc/bls12-381"
)

type job struct {
	Pubkeys   []string `json:"pubkeys"`
	Message   string   `json:"message"`
	Signature string   `json:"signature"`
}

var dst = []byte("BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_POP_")

func unhex(s string) ([]byte, error) { return hex.DecodeString(strings.TrimPrefix(s, "0x")) }

func verify(j job) bool {
	if len(j.Pubkeys) == 0 {
		return false
	}
	var agg bls12381.G1Jac
	for _, p := range j.Pubkeys {
		b, err := unhex(p)
		if err != nil || len(b) != 48 {
			return false
		}
		var pk bls12381.G1Affine
		if _, err := pk.SetBytes(b); err != nil { // decompression with curve and subgroup check
			return false
		}
		if pk.IsInfinity() {
			return false
		}
		agg.AddMixed(&pk)
	}
	sb, err := unhex(j.Signature)
	if err != nil || len(sb) != 96 {
		return false
	}
	var sig bls12381.G2Affine
	if _, err := sig.SetBytes(sb); err != nil {
		return false
	}
	msg, err := unhex(j.Message)
	if err != nil {
		return false
	}
	h, err := bls12381.HashToG2(msg, dst)
	if err != nil {
		return false
	}
	var aggAff, negG1 bls12381.G1Affine
	aggAff.FromJacobian(&agg)
	_, _, g1, _ := bls12381.Generators()
	negG1.Neg(&g1)
	ok, err := bls12381.PairingCheck([]bls12381.G1Affine{aggAff, negG1}, []bls12381.G2Affine{h, sig})
	return err == nil && ok
}

func main() {
	raw, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	var jobs []job
	if err := json.Unmarshal(raw, &jobs); err != nil {
		panic(err)
	}
	out := make([]bool, len(jobs))
	for i, j := range jobs {
		out[i] = verify(j)
	}
	b, _ := json.Marshal(out)
	fmt.Println(string(b))
}
