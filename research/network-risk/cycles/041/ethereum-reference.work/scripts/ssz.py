"""SSZ hash tree roots for the containers of the light client protocol, written for cycle 41.

Only what the check needs: BeaconBlockHeader, ExecutionPayloadHeader (Deneb layout, unchanged in Electra and
Fulu), SyncCommittee, SigningData, ForkData, LightClientHeader, and Merkle branch checks by generalized index.
Field order and types follow specs/phase0/beacon-chain.md, specs/altair/beacon-chain.md,
specs/deneb/beacon-chain.md and specs/capella/light-client/sync-protocol.md of ethereum/consensus-specs.
"""
import hashlib

def sha(b): return hashlib.sha256(b).digest()
ZERO = [bytes(32)]
for _ in range(64): ZERO.append(sha(ZERO[-1] + ZERO[-1]))

def merkleize(chunks, limit=None):
    """Root of chunks padded with zero chunks to the next power of two of limit (or of their count)."""
    n = len(chunks) if limit is None else limit
    if len(chunks) > n: raise ValueError("too many chunks")
    depth = max(n - 1, 0).bit_length()
    layer = list(chunks)
    for d in range(depth):
        if len(layer) % 2: layer.append(ZERO[d])
        layer = [sha(layer[i] + layer[i + 1]) for i in range(0, len(layer), 2)]
    return layer[0] if layer else ZERO[depth]

def mix_in_length(root, n): return sha(root + n.to_bytes(32, "little"))
def u64(n): return int(n).to_bytes(8, "little") + bytes(24)
def u256(n): return int(n).to_bytes(32, "little")
def hx(s):
    return bytes.fromhex(s[2:] if s.startswith("0x") else s)
def fixed(s, n):
    b = hx(s) if isinstance(s, str) else bytes(s)
    if len(b) != n: raise ValueError(f"expected {n} bytes, got {len(b)}")
    return b
def bytes_root(b):
    """Root of a ByteVector."""
    b = b + bytes(-len(b) % 32)
    return merkleize([b[i:i + 32] for i in range(0, len(b), 32)])
def bytelist_root(b, limit_bytes):
    padded = b + bytes(-len(b) % 32)
    return mix_in_length(merkleize([padded[i:i + 32] for i in range(0, len(padded), 32)], (limit_bytes + 31) // 32), len(b))

def htr_beacon_header(h):
    return merkleize([u64(h["slot"]), u64(h["proposer_index"]), fixed(h["parent_root"], 32), fixed(h["state_root"], 32),
                      fixed(h["body_root"], 32)])

def htr_execution_header(e):
    """ExecutionPayloadHeader, 17 fields (Deneb)."""
    return merkleize([
        fixed(e["parent_hash"], 32), bytes_root(fixed(e["fee_recipient"], 20)), fixed(e["state_root"], 32),
        fixed(e["receipts_root"], 32), bytes_root(fixed(e["logs_bloom"], 256)), fixed(e["prev_randao"], 32),
        u64(e["block_number"]), u64(e["gas_limit"]), u64(e["gas_used"]), u64(e["timestamp"]),
        bytelist_root(hx(e["extra_data"]), 32), u256(e["base_fee_per_gas"]), fixed(e["block_hash"], 32),
        fixed(e["transactions_root"], 32), fixed(e["withdrawals_root"], 32), u64(e["blob_gas_used"]), u64(e["excess_blob_gas"])])

def htr_sync_committee(sc):
    keys = [bytes_root(fixed(k, 48)) for k in sc["pubkeys"]]
    if len(keys) != 512: raise ValueError("committee size")
    return merkleize([merkleize(keys), bytes_root(fixed(sc["aggregate_pubkey"], 48))])

def htr_signing_data(object_root, domain): return merkleize([fixed(object_root, 32), fixed(domain, 32)])
def htr_fork_data(version, gvr): return merkleize([fixed(version, 4) + bytes(28), fixed(gvr, 32)])

def htr_light_client_header(h):
    br = [fixed(x, 32) for x in h["execution_branch"]]
    if len(br) != 4: raise ValueError("execution branch length")
    return merkleize([htr_beacon_header(h["beacon"]), htr_execution_header(h["execution"]), merkleize(br)])

def branch_root(leaf, branch, gindex):
    """Root reached from leaf by the branch at a generalized index. The branch length must equal the depth."""
    depth = gindex.bit_length() - 1
    if len(branch) != depth: raise ValueError(f"branch has {len(branch)} nodes, depth is {depth}")
    index = gindex - (1 << depth); v = leaf
    for i, sib in enumerate(branch):
        sib = fixed(sib, 32)
        v = sha(sib + v) if (index >> i) & 1 else sha(v + sib)
    return v

def is_valid_branch(leaf, branch, gindex, root): return branch_root(leaf, branch, gindex) == root

# ---------------------------------------------------------------- signing domain
DOMAIN_SYNC_COMMITTEE = bytes.fromhex("07000000")
def compute_domain(domain_type, fork_version, genesis_validators_root):
    return domain_type + htr_fork_data(fork_version, genesis_validators_root)[:28]
def compute_signing_root(object_root, domain): return htr_signing_data(object_root, domain)
