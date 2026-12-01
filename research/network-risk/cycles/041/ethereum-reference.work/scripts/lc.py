"""Light client checks of the Altair sync protocol (with the Capella, Deneb and Electra changes), cycle 41.

Follows validate_light_client_update and validate_light_client_bootstrap of
specs/altair/light-client/sync-protocol.md and the header check of specs/deneb/light-client/sync-protocol.md.
The BLS check is passed in as a function so that two implementations can be used on the same job.
"""
import re
import ssz

SLOTS_PER_EPOCH, EPOCHS_PER_PERIOD, COMMITTEE = 32, 256, 512
FINALIZED_ROOT_GINDEX_ELECTRA, CURRENT_SC_GINDEX_ELECTRA, NEXT_SC_GINDEX_ELECTRA = 169, 86, 87
EXECUTION_PAYLOAD_GINDEX = 25

def period_of(slot): return int(slot) // (SLOTS_PER_EPOCH * EPOCHS_PER_PERIOD)

def fork_schedule(config_yaml_path):
    """[(epoch, version bytes, name)] from configs/mainnet.yaml of consensus-specs."""
    t = open(config_yaml_path).read()
    ver = dict(re.findall(r"^(\w+)_FORK_VERSION: (0x[0-9a-f]{8})", t, re.M))
    ep = dict(re.findall(r"^(\w+)_FORK_EPOCH: (\d+)", t, re.M))
    out = [(0, bytes.fromhex(ver["GENESIS"][2:]), "GENESIS")]
    for name, e in ep.items(): out.append((int(e), bytes.fromhex(ver[name][2:]), name))
    return sorted(out)

def fork_version_at(schedule, epoch):
    cur = None
    for e, v, name in schedule:
        if e <= epoch: cur = (v, name)
    return cur

def bits_of(hexstr):
    b = ssz.hx(hexstr)
    if len(b) != COMMITTEE // 8: raise ValueError("sync_committee_bits length")
    return [(b[i // 8] >> (i % 8)) & 1 for i in range(COMMITTEE)]

class Reject(Exception): pass
def need(cond, why):
    if not cond: raise Reject(why)

def check_header(h, name):
    """is_valid_light_client_header for Deneb and later: the execution header is under the beacon body root."""
    need(ssz.is_valid_branch(ssz.htr_execution_header(h["execution"]), h["execution_branch"], EXECUTION_PAYLOAD_GINDEX,
                             ssz.fixed(h["beacon"]["body_root"], 32)), f"{name}: execution branch does not reach the body root")

def check_bootstrap(bs, trusted_root):
    """validate_light_client_bootstrap. Returns the committee and its period."""
    h = bs["header"]
    check_header(h, "bootstrap header")
    root = ssz.htr_beacon_header(h["beacon"])
    need(root == ssz.fixed(trusted_root, 32), "bootstrap header root is not the trusted block root")
    sc = bs["current_sync_committee"]
    need(ssz.is_valid_branch(ssz.htr_sync_committee(sc), bs["current_sync_committee_branch"], CURRENT_SC_GINDEX_ELECTRA,
                             ssz.fixed(h["beacon"]["state_root"], 32)), "current sync committee branch does not reach the state root")
    return sc, period_of(h["beacon"]["slot"])

def check_update(u, committee, committee_period, gvr, schedule, bls_fast_aggregate_verify, min_participants=342,
                 require_finality=True, require_next_committee=False, domain_type=ssz.DOMAIN_SYNC_COMMITTEE):
    """validate_light_client_update for one update signed by `committee`, the committee of committee_period.
    Returns a dict of everything derived. Raises Reject with the reason on the first failed check."""
    out = {}
    bits = bits_of(u["sync_aggregate"]["sync_committee_bits"])
    n = sum(bits); out["participants"] = n
    need(n >= 1, "no participants")
    need(n >= min_participants, f"participation {n} below {min_participants}")
    att, sig_slot = u["attested_header"], int(u["signature_slot"])
    check_header(att, "attested header")
    att_slot = int(att["beacon"]["slot"])
    need(sig_slot > att_slot, "signature slot not after attested slot")
    need(period_of(sig_slot) == committee_period, f"signature period {period_of(sig_slot)} is not the committee's period {committee_period}")
    out.update(attestedSlot=att_slot, signatureSlot=sig_slot, signaturePeriod=period_of(sig_slot))
    if require_finality:
        fin = u["finalized_header"]
        check_header(fin, "finalized header")
        fin_slot = int(fin["beacon"]["slot"])
        need(att_slot >= fin_slot, "finalized slot after attested slot")
        fin_root = ssz.htr_beacon_header(fin["beacon"])
        need(ssz.is_valid_branch(fin_root, u["finality_branch"], FINALIZED_ROOT_GINDEX_ELECTRA, ssz.fixed(att["beacon"]["state_root"], 32)),
             "finality branch does not reach the attested state root")
        e = fin["execution"]
        out["finalized"] = {"slot": fin_slot, "beaconRoot": "0x" + fin_root.hex(), "beaconParentRoot": fin["beacon"]["parent_root"],
                            "beaconStateRoot": fin["beacon"]["state_root"],
                            "executionBlockNumber": int(e["block_number"]), "executionBlockHash": e["block_hash"],
                            "executionStateRoot": e["state_root"], "executionParentHash": e["parent_hash"],
                            "executionReceiptsRoot": e["receipts_root"], "executionTimestamp": int(e["timestamp"])}
    if require_next_committee:
        nsc = u["next_sync_committee"]
        need(period_of(att_slot) == committee_period, "attested header is not in the committee's period")
        need(ssz.is_valid_branch(ssz.htr_sync_committee(nsc), u["next_sync_committee_branch"], NEXT_SC_GINDEX_ELECTRA,
                                 ssz.fixed(att["beacon"]["state_root"], 32)), "next sync committee branch does not reach the attested state root")
        out["nextCommitteeRoot"] = "0x" + ssz.htr_sync_committee(nsc).hex()
    epoch = (max(sig_slot, 1) - 1) // SLOTS_PER_EPOCH
    version, fork_name = fork_version_at(schedule, epoch)
    domain = ssz.compute_domain(domain_type, version, ssz.fixed(gvr, 32))
    att_root = ssz.htr_beacon_header(att["beacon"])
    signing_root = ssz.compute_signing_root(att_root, domain)
    pks = [ssz.fixed(k, 48) for b, k in zip(bits, committee["pubkeys"]) if b]
    sig = ssz.fixed(u["sync_aggregate"]["sync_committee_signature"], 96)
    out.update(forkVersion="0x" + version.hex(), forkName=fork_name, domain="0x" + domain.hex(),
               attestedBeaconRoot="0x" + att_root.hex(), attestedStateRoot=att["beacon"]["state_root"],
               signingRoot="0x" + signing_root.hex())
    out["blsJob"] = {"pubkeys": ["0x" + k.hex() for k in pks], "message": "0x" + signing_root.hex(), "signature": "0x" + sig.hex()}
    need(bls_fast_aggregate_verify(pks, signing_root, sig), "FastAggregateVerify is false")
    return out
