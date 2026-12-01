// golc: a second implementation of the light client check of scripts/lc.py, in Go.
// It shares no code with the Python: SSZ merkleization is written here on crypto/sha256, the BLS check is
// gnark-crypto, and the fork schedule and genesis validators root are the constants of go-ethereum's
// beacon/params/networks.go (MainnetLightConfig), typed below, where the Python reads configs/mainnet.yaml.
//
//	golc <trusted root hex> <bootstrap.json> <updates.json.gz or "-"> <finality_update.json or "-">
//
// Prints one JSON object: the committee root per period, participation, and the finalized execution header
// fields of the finality update, or the first failed check.
package main

import (
	"compress/gzip"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"math/big"
	"os"
	"strconv"
	"strings"

	bls12381 "github.com/consensys/gnark-crypto/ecc/bls12-381"
)

type B32 = [32]byte

var genesisValidatorsRoot = mustHex32("0x4b363db94e286120d76eb905340fdd4e54bfe9f06bf33ff6cf5ad27f511bfe95")
var forks = []struct {
	epoch   uint64
	version [4]byte
}{{0, [4]byte{0, 0, 0, 0}}, {74240, [4]byte{1, 0, 0, 0}}, {144896, [4]byte{2, 0, 0, 0}}, {194048, [4]byte{3, 0, 0, 0}},
	{269568, [4]byte{4, 0, 0, 0}}, {364032, [4]byte{5, 0, 0, 0}}, {411392, [4]byte{6, 0, 0, 0}}}

type BeaconHeader struct {
	Slot          string `json:"slot"`
	ProposerIndex string `json:"proposer_index"`
	ParentRoot    string `json:"parent_root"`
	StateRoot     string `json:"state_root"`
	BodyRoot      string `json:"body_root"`
}
type ExecHeader struct {
	ParentHash       string `json:"parent_hash"`
	FeeRecipient     string `json:"fee_recipient"`
	StateRoot        string `json:"state_root"`
	ReceiptsRoot     string `json:"receipts_root"`
	LogsBloom        string `json:"logs_bloom"`
	PrevRandao       string `json:"prev_randao"`
	BlockNumber      string `json:"block_number"`
	GasLimit         string `json:"gas_limit"`
	GasUsed          string `json:"gas_used"`
	Timestamp        string `json:"timestamp"`
	ExtraData        string `json:"extra_data"`
	BaseFeePerGas    string `json:"base_fee_per_gas"`
	BlockHash        string `json:"block_hash"`
	TransactionsRoot string `json:"transactions_root"`
	WithdrawalsRoot  string `json:"withdrawals_root"`
	BlobGasUsed      string `json:"blob_gas_used"`
	ExcessBlobGas    string `json:"excess_blob_gas"`
}
type LCHeader struct {
	Beacon          BeaconHeader `json:"beacon"`
	Execution       ExecHeader   `json:"execution"`
	ExecutionBranch []string     `json:"execution_branch"`
}
type SyncCommittee struct {
	Pubkeys         []string `json:"pubkeys"`
	AggregatePubkey string   `json:"aggregate_pubkey"`
}
type Update struct {
	AttestedHeader          LCHeader       `json:"attested_header"`
	NextSyncCommittee       *SyncCommittee `json:"next_sync_committee"`
	NextSyncCommitteeBranch []string       `json:"next_sync_committee_branch"`
	FinalizedHeader         LCHeader       `json:"finalized_header"`
	FinalityBranch          []string       `json:"finality_branch"`
	SyncAggregate           struct {
		Bits string `json:"sync_committee_bits"`
		Sig  string `json:"sync_committee_signature"`
	} `json:"sync_aggregate"`
	SignatureSlot string `json:"signature_slot"`
}
type Bootstrap struct {
	Header                     LCHeader      `json:"header"`
	CurrentSyncCommittee       SyncCommittee `json:"current_sync_committee"`
	CurrentSyncCommitteeBranch []string      `json:"current_sync_committee_branch"`
}

func unhex(s string) []byte {
	b, err := hex.DecodeString(strings.TrimPrefix(s, "0x"))
	if err != nil {
		panic(err)
	}
	return b
}
func mustHex32(s string) B32 {
	b := unhex(s)
	if len(b) != 32 {
		panic("not 32 bytes: " + s)
	}
	var o B32
	copy(o[:], b)
	return o
}
func h2(a, b B32) B32 { return sha256.Sum256(append(append([]byte{}, a[:]...), b[:]...)) }

var zeroHashes = func() [40]B32 {
	var z [40]B32
	for i := 1; i < 40; i++ {
		z[i] = h2(z[i-1], z[i-1])
	}
	return z
}()

// merkleize pads to the next power of two of limit (limit 0: of the chunk count).
func merkleize(chunks []B32, limit int) B32 {
	n := len(chunks)
	if limit > 0 {
		if n > limit {
			panic("too many chunks")
		}
		n = limit
	}
	depth := 0
	for (1 << depth) < n {
		depth++
	}
	layer := append([]B32{}, chunks...)
	for d := 0; d < depth; d++ {
		if len(layer)%2 == 1 {
			layer = append(layer, zeroHashes[d])
		}
		next := make([]B32, len(layer)/2)
		for i := range next {
			next[i] = h2(layer[2*i], layer[2*i+1])
		}
		layer = next
	}
	if len(layer) == 0 {
		return zeroHashes[depth]
	}
	return layer[0]
}
func u64chunk(s string) B32 {
	v, err := strconv.ParseUint(s, 10, 64)
	if err != nil {
		panic(err)
	}
	var o B32
	binary.LittleEndian.PutUint64(o[:8], v)
	return o
}
func bytesChunks(b []byte) []B32 {
	var out []B32
	for i := 0; i < len(b); i += 32 {
		var c B32
		copy(c[:], b[i:])
		out = append(out, c)
	}
	return out
}
func fixedRoot(s string, n int) B32 {
	b := unhex(s)
	if len(b) != n {
		panic(fmt.Sprintf("expected %d bytes", n))
	}
	return merkleize(bytesChunks(b), 0)
}
func beaconRoot(h BeaconHeader) B32 {
	return merkleize([]B32{u64chunk(h.Slot), u64chunk(h.ProposerIndex), mustHex32(h.ParentRoot), mustHex32(h.StateRoot), mustHex32(h.BodyRoot)}, 0)
}
func execRoot(e ExecHeader) B32 {
	extra := unhex(e.ExtraData)
	var lenChunk B32
	binary.LittleEndian.PutUint64(lenChunk[:8], uint64(len(extra)))
	extraRoot := h2(merkleize(bytesChunks(extra), 1), lenChunk)
	bf, ok := new(big.Int).SetString(e.BaseFeePerGas, 10)
	if !ok {
		panic("base fee")
	}
	var bfc B32
	be := bf.Bytes()
	for i := range be {
		bfc[i] = be[len(be)-1-i]
	}
	return merkleize([]B32{mustHex32(e.ParentHash), fixedRoot(e.FeeRecipient, 20), mustHex32(e.StateRoot), mustHex32(e.ReceiptsRoot),
		fixedRoot(e.LogsBloom, 256), mustHex32(e.PrevRandao), u64chunk(e.BlockNumber), u64chunk(e.GasLimit), u64chunk(e.GasUsed),
		u64chunk(e.Timestamp), extraRoot, bfc, mustHex32(e.BlockHash), mustHex32(e.TransactionsRoot), mustHex32(e.WithdrawalsRoot),
		u64chunk(e.BlobGasUsed), u64chunk(e.ExcessBlobGas)}, 0)
}
func committeeRoot(c SyncCommittee) B32 {
	if len(c.Pubkeys) != 512 {
		panic("committee size")
	}
	leaves := make([]B32, 512)
	for i, k := range c.Pubkeys {
		leaves[i] = fixedRoot(k, 48)
	}
	return h2(merkleize(leaves, 0), fixedRoot(c.AggregatePubkey, 48))
}
func branchOK(leaf B32, branch []string, gindex uint64, root B32) bool {
	depth := 0
	for (gindex >> (depth + 1)) != 0 {
		depth++
	}
	if len(branch) != depth {
		return false
	}
	idx := gindex - (1 << depth)
	v := leaf
	for i, s := range branch {
		sib := mustHex32(s)
		if (idx>>i)&1 == 1 {
			v = h2(sib, v)
		} else {
			v = h2(v, sib)
		}
	}
	return v == root
}
func headerOK(h LCHeader) bool { return branchOK(execRoot(h.Execution), h.ExecutionBranch, 25, mustHex32(h.Beacon.BodyRoot)) }
func slotOf(s string) uint64 {
	v, err := strconv.ParseUint(s, 10, 64)
	if err != nil {
		panic(err)
	}
	return v
}

var dst = []byte("BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_POP_")

func fastAggregateVerify(pks [][]byte, msg []byte, sigb []byte) bool {
	if len(pks) == 0 {
		return false
	}
	var agg bls12381.G1Jac
	for _, b := range pks {
		var pk bls12381.G1Affine
		if _, err := pk.SetBytes(b); err != nil || pk.IsInfinity() {
			return false
		}
		agg.AddMixed(&pk)
	}
	var sig bls12381.G2Affine
	if _, err := sig.SetBytes(sigb); err != nil {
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

type result struct {
	Participants int    `json:"participants"`
	SigSlot      uint64 `json:"signatureSlot"`
	AttSlot      uint64 `json:"attestedSlot"`
	ForkVersion  string `json:"forkVersion"`
	SigningRoot  string `json:"signingRoot"`
}

// checkUpdate returns "" when every check passes.
func checkUpdate(u Update, c SyncCommittee, period uint64, needNext bool) (result, string) {
	var r result
	bits := unhex(u.SyncAggregate.Bits)
	if len(bits) != 64 {
		return r, "bits length"
	}
	var pks [][]byte
	for i := 0; i < 512; i++ {
		if (bits[i/8]>>(uint(i)%8))&1 == 1 {
			pks = append(pks, unhex(c.Pubkeys[i]))
		}
	}
	r.Participants = len(pks)
	if len(pks) < 342 {
		return r, "participation below 342"
	}
	if !headerOK(u.AttestedHeader) {
		return r, "attested execution branch"
	}
	att, sig := slotOf(u.AttestedHeader.Beacon.Slot), slotOf(u.SignatureSlot)
	r.AttSlot, r.SigSlot = att, sig
	if sig <= att {
		return r, "signature slot"
	}
	if sig/8192 != period {
		return r, "signature period"
	}
	attState := mustHex32(u.AttestedHeader.Beacon.StateRoot)
	if !headerOK(u.FinalizedHeader) {
		return r, "finalized execution branch"
	}
	if slotOf(u.FinalizedHeader.Beacon.Slot) > att {
		return r, "finalized after attested"
	}
	if !branchOK(beaconRoot(u.FinalizedHeader.Beacon), u.FinalityBranch, 169, attState) {
		return r, "finality branch"
	}
	if needNext {
		if att/8192 != period {
			return r, "attested period"
		}
		if u.NextSyncCommittee == nil || !branchOK(committeeRoot(*u.NextSyncCommittee), u.NextSyncCommitteeBranch, 87, attState) {
			return r, "next committee branch"
		}
	}
	epoch := (sig - 1) / 32
	var version [4]byte
	for _, f := range forks {
		if f.epoch <= epoch {
			version = f.version
		}
	}
	var vchunk B32
	copy(vchunk[:4], version[:])
	forkDataRoot := h2(vchunk, genesisValidatorsRoot)
	var domain B32
	copy(domain[:4], []byte{7, 0, 0, 0})
	copy(domain[4:], forkDataRoot[:28])
	signingRoot := h2(beaconRoot(u.AttestedHeader.Beacon), domain)
	r.ForkVersion = "0x" + hex.EncodeToString(version[:])
	r.SigningRoot = "0x" + hex.EncodeToString(signingRoot[:])
	if !fastAggregateVerify(pks, signingRoot[:], unhex(u.SyncAggregate.Sig)) {
		return r, "FastAggregateVerify is false"
	}
	return r, ""
}

func readJSON(path string, v interface{}) {
	f, err := os.Open(path)
	if err != nil {
		panic(err)
	}
	defer f.Close()
	var rd io.Reader = f
	if strings.HasSuffix(path, ".gz") {
		g, err := gzip.NewReader(f)
		if err != nil {
			panic(err)
		}
		rd = g
	}
	if err := json.NewDecoder(rd).Decode(v); err != nil {
		panic(err)
	}
}

func main() {
	out := map[string]interface{}{"ok": false}
	defer func() {
		b, _ := json.MarshalIndent(out, "", " ")
		fmt.Println(string(b))
	}()
	trusted := mustHex32(os.Args[1])
	var bs struct {
		Data Bootstrap `json:"data"`
	}
	readJSON(os.Args[2], &bs)
	b := bs.Data
	if !headerOK(b.Header) || beaconRoot(b.Header.Beacon) != trusted {
		out["fail"] = "bootstrap header is not the trusted root"
		return
	}
	cr := committeeRoot(b.CurrentSyncCommittee)
	if !branchOK(cr, b.CurrentSyncCommitteeBranch, 86, mustHex32(b.Header.Beacon.StateRoot)) {
		out["fail"] = "bootstrap committee branch"
		return
	}
	period := slotOf(b.Header.Beacon.Slot) / 8192
	committee := b.CurrentSyncCommittee
	out["firstPeriod"] = period
	out["firstCommitteeRoot"] = "0x" + hex.EncodeToString(cr[:])
	minPart := 512
	versions := map[string]int{}
	var stopAt uint64 // the walk stops at the period in which the finality update is signed
	if os.Args[4] != "-" {
		var fu0 struct {
			Data Update `json:"data"`
		}
		readJSON(os.Args[4], &fu0)
		stopAt = slotOf(fu0.Data.SignatureSlot) / 8192
	}
	if os.Args[3] != "-" {
		var ups []struct {
			Data Update `json:"data"`
		}
		readJSON(os.Args[3], &ups)
		byPeriod := map[uint64]Update{}
		for _, u := range ups {
			p := slotOf(u.Data.AttestedHeader.Beacon.Slot) / 8192
			if _, seen := byPeriod[p]; !seen {
				byPeriod[p] = u.Data
			}
		}
		handovers := 0
		for {
			u, ok := byPeriod[period]
			if !ok || (stopAt != 0 && period >= stopAt) {
				break
			}
			r, fail := checkUpdate(u, committee, period, true)
			if fail != "" {
				out["fail"] = fmt.Sprintf("period %d: %s", period, fail)
				return
			}
			if r.Participants < minPart {
				minPart = r.Participants
			}
			versions[r.ForkVersion]++
			committee = *u.NextSyncCommittee
			period++
			handovers++
		}
		out["handovers"] = handovers
		out["minParticipants"] = minPart
		out["forkVersionsUsed"] = versions
	}
	cr = committeeRoot(committee)
	out["lastPeriod"] = period
	out["lastCommitteeRoot"] = "0x" + hex.EncodeToString(cr[:])
	if os.Args[4] != "-" {
		var fu struct {
			Data Update `json:"data"`
		}
		readJSON(os.Args[4], &fu)
		u := fu.Data
		r, fail := checkUpdate(u, committee, period, false)
		if fail != "" {
			out["fail"] = "finality update: " + fail
			return
		}
		e := u.FinalizedHeader.Execution
		fr := beaconRoot(u.FinalizedHeader.Beacon)
		out["finality"] = map[string]interface{}{"participants": r.Participants, "signatureSlot": r.SigSlot, "attestedSlot": r.AttSlot,
			"forkVersion": r.ForkVersion, "signingRoot": r.SigningRoot, "finalizedSlot": u.FinalizedHeader.Beacon.Slot,
			"finalizedBeaconRoot": "0x" + hex.EncodeToString(fr[:]), "executionBlockNumber": e.BlockNumber,
			"executionBlockHash": e.BlockHash, "executionStateRoot": e.StateRoot, "executionReceiptsRoot": e.ReceiptsRoot}
	}
	out["ok"] = true
}
