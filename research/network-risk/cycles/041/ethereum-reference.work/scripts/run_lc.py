"""Verify the sync committee signature chain for the files in raw/ and plant faults.

  run_lc.py <work dir> <finality update tag> <out json> <jobs json>

Chain checked:
  T0 (trusted block root, period N-1) -> bootstrap -> committee N-1
  update of period N-1, signed by committee N-1 -> next committee = committee N
  T1 (trusted block root, period N) -> bootstrap -> committee N, must equal the one above
  finality updates from two operators, signed by committee N -> finalized beacon header -> execution header

Every BLS job that reaches the pairing is written to <jobs json> with this script's verdict, for the second
implementation (build/gnark/gnarkverify) to repeat.
"""
import sys, os, json, copy, glob, hashlib, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bls381, ssz, lc

work, tag, outp, jobsp = sys.argv[1:5]
raw = os.path.join(work, "raw")
def load(name): return json.load(open(os.path.join(raw, name)))
def sha(name): return hashlib.sha256(open(os.path.join(raw, name), "rb").read()).hexdigest()

suite = bls381.Suite(os.path.join(work, "dl/rfc/rfc9380.txt"))
schedule = lc.fork_schedule(os.path.join(work, "dl/specs/configs_mainnet.yaml"))
validated = {}
jobs = []
def bls(pks, msg, sig, note="real"):
    ok = bls381.fast_aggregate_verify(suite, pks, msg, sig, validated)
    jobs.append({"note": note, "pubkeys": ["0x" + k.hex() for k in pks], "message": "0x" + msg.hex(), "signature": "0x" + sig.hex(), "python": ok})
    return ok

res = {"inputs": {}, "steps": [], "faults": [], "ok": True}
def step(name, fn):
    t = time.time()
    try: r = fn(); r = {"step": name, "ok": True, **(r or {})}
    except lc.Reject as e: r = {"step": name, "ok": False, "reject": str(e)}; res["ok"] = False
    r["seconds"] = round(time.time() - t, 2); res["steps"].append(r); print(json.dumps({k: v for k, v in r.items() if k != "blsJob"})[:700], flush=True)
    return r

# ---- genesis validators root: two beacon operators and the eth-clients/mainnet metadata file
g = [load("genesis-publicnode.json")["data"]["genesis_validators_root"], load("genesis-lodestar.json")["data"]["genesis_validators_root"]]
import re
gsrc = open(os.path.join(work, "dl/specs/ethereum_go-ethereum_master_beacon_params_networks.go")).read()
meta = re.search(r'MainnetLightConfig = \(&ChainConfig\{\s*GenesisValidatorsRoot: common.HexToHash\("(0x[0-9a-f]{64})"\)', gsrc).group(1)
g += [json.load(open(f))["data"]["genesis_validators_root"] for f in sorted(glob.glob(os.path.join(raw, "genesis-cpz-*.json")))]
assert all(x == meta for x in g), (g, meta)
gvr = g[0]; res["genesisValidatorsRoot"] = {"value": gvr, "sources": ["publicnode beacon API", "lodestar beacon API", "%d Checkpointz operators" % (len(g) - 2),
    "go-ethereum master beacon/params/networks.go MainnetLightConfig"]}

# ---- trusted roots: the Checkpointz operators
slots = {}
for f in sorted(glob.glob(os.path.join(raw, "cpz-slots-*.json"))):
    op = os.path.basename(f)[len("cpz-slots-"):-5]
    for x in json.load(open(f))["data"]["slots"]:
        if "block_root" in x: slots.setdefault(int(x["slot"]), {}).setdefault(x["block_root"], []).append(op)
def trusted(slot):
    m = slots[slot]; assert len(m) == 1, f"operators disagree at slot {slot}: {m}"
    root, ops = next(iter(m.items())); return root, ops
T0_SLOT, T1_SLOT = 15769152, 15769760
T0, ops0 = trusted(T0_SLOT); T1, ops1 = trusted(T1_SLOT)
res["trustedRoots"] = {"T0": {"slot": T0_SLOT, "period": lc.period_of(T0_SLOT), "root": T0, "operators": ops0},
                       "T1": {"slot": T1_SLOT, "period": lc.period_of(T1_SLOT), "root": T1, "operators": ops1}}

def lower(x):
    """Hex strings in lower case: Lodestar prints fee_recipient with an EIP-55 checksum, Lighthouse does not."""
    if isinstance(x, dict): return {k: lower(v) for k, v in x.items()}
    if isinstance(x, list): return [lower(v) for v in x]
    return x.lower() if isinstance(x, str) else x
def load(name): return lower(json.load(open(os.path.join(raw, name))))
def same_from_both(name):
    a, b = load(name.format("publicnode")), load(name.format("lodestar"))
    da = a["data"] if isinstance(a, dict) else [x["data"] for x in a]
    db = b["data"] if isinstance(b, dict) else [x["data"] for x in b]
    res["inputs"][name] = {"publicnodeSha256": sha(name.format("publicnode")), "lodestarSha256": sha(name.format("lodestar")), "dataEqual": da == db}
    assert da == db, name
    return da

bs0 = same_from_both("bootstrap-15769152-{}.json")
bs1 = same_from_both("bootstrap-15769760-{}.json")
upds = same_from_both("updates-1923-3-{}.json")
upd = {lc.period_of(u["attested_header"]["beacon"]["slot"]): u for u in upds}

state = {}
def s_bootstrap0():
    sc, per = lc.check_bootstrap(bs0, T0); state["c0"], state["p0"] = sc, per
    return {"period": per, "committeeRoot": "0x" + ssz.htr_sync_committee(sc).hex(), "headerSlot": bs0["header"]["beacon"]["slot"]}
step("bootstrap at T0", s_bootstrap0)
def s_update():
    u = upd[state["p0"]]
    r = lc.check_update(u, state["c0"], state["p0"], gvr, schedule, bls, require_finality=True, require_next_committee=True)
    state["cnext"] = u["next_sync_committee"]; return r
r_upd = step("period update signed by committee of T0, carries next committee", s_update)
def s_bootstrap1():
    sc, per = lc.check_bootstrap(bs1, T1); state["c1"], state["p1"] = sc, per
    lc.need(per == state["p0"] + 1, "T1 is not in the period after T0")
    lc.need(sc == state["cnext"], "committee of T1 bootstrap differs from next committee of the signed update")
    return {"period": per, "committeeRoot": "0x" + ssz.htr_sync_committee(sc).hex(), "equalsNextCommitteeOfSignedUpdate": True}
step("bootstrap at T1 equals handed over committee", s_bootstrap1)

fus = {}
for op in ("publicnode", "lodestar"):
    name = f"fu-{op}-{tag}.json"; fu = load(name)["data"]; fus[op] = fu
    res["inputs"][name] = {"sha256": sha(name)}
    step(f"finality update from {op}", lambda fu=fu: lc.check_update(fu, state["c1"], state["p1"], gvr, schedule, bls))
if state["p1"] in upd:
    step("period update of the current period (best update so far)", lambda: lc.check_update(upd[state["p1"]], state["c1"], state["p1"], gvr, schedule, bls, require_next_committee=True))
fins = [s["finalized"] for s in res["steps"] if s["step"].startswith("finality update") and s["ok"]]
res["finalizedAgreeAcrossOperators"] = len(fins) == 2 and fins[0] == fins[1]
res["signed"] = fins[0] if fins else None
real_ok = res["ok"]

# ---------------------------------------------------------------- planted faults
fu = fus["publicnode"]; c1 = state["c1"]; p1 = state["p1"]
def flip(hexstr, bit=0):
    b = bytearray(ssz.hx(hexstr)); b[len(b) // 2] ^= 1 << bit; return "0x" + bytes(b).hex()
def plant(kind, name, fn, expect_reject=True):
    n0 = len(jobs)
    try: fn(); got = "accepted"
    except lc.Reject as e: got = "rejected: " + str(e)
    except Exception as e: got = "rejected: exception " + repr(e)[:120]
    for j in jobs[n0:]: j["note"] = "fault: " + name
    caught = got.startswith("rejected")
    res["faults"].append({"kind": kind, "fault": name, "result": got, "caught": caught, "expectedReject": expect_reject, "reachedPairing": len(jobs) > n0})
    print(("caught  " if caught else "PASSED  ") + name + " -> " + got[:90], flush=True)
def upd_fault(kind, name, mut, **kw):
    def run():
        u, c = copy.deepcopy(fu), copy.deepcopy(c1); args = dict(committee_period=p1, gvr=gvr, schedule=schedule, bls=bls)
        r = mut(u, c, args) or {}
        lc.check_update(u, c, args["committee_period"], args["gvr"], args["schedule"], args["bls"], **{**kw, **r})
    plant(kind, name, run)

bits = lc.bits_of(fu["sync_aggregate"]["sync_committee_bits"])
set_idx = [i for i, b in enumerate(bits) if b]; unset_idx = [i for i, b in enumerate(bits) if not b]
def setbits(u, clear=(), setb=()):
    b = bytearray(ssz.hx(u["sync_aggregate"]["sync_committee_bits"]))
    for i in clear: b[i // 8] &= ~(1 << (i % 8)) & 255
    for i in setb: b[i // 8] |= 1 << (i % 8)
    u["sync_aggregate"]["sync_committee_bits"] = "0x" + bytes(b).hex()

# signing root
def m(u, c, a): u["attested_header"]["beacon"]["slot"] = str(int(u["attested_header"]["beacon"]["slot"]) - 1)
upd_fault("signing root", "attested slot minus one", m)
def m(u, c, a): u["attested_header"]["beacon"]["proposer_index"] = str(int(u["attested_header"]["beacon"]["proposer_index"]) + 1)
upd_fault("signing root", "attested proposer index plus one", m)
def m(u, c, a): u["attested_header"]["beacon"]["parent_root"] = flip(u["attested_header"]["beacon"]["parent_root"])
upd_fault("signing root", "one bit of attested parent root", m)
for bitpos in (0, 255):
    def m(u, c, a, bitpos=bitpos):
        def b2(pks, msg, sig):
            mm = bytearray(msg); mm[bitpos // 8] ^= 1 << (bitpos % 8); return bls(pks, bytes(mm), sig)
        a["bls"] = b2
    upd_fault("signing root", f"bit {bitpos} of the signing root itself", m)
# participant bits
upd_fault("participant bit", f"clear set bit {set_idx[0]}", lambda u, c, a: setbits(u, clear=[set_idx[0]]))
upd_fault("participant bit", f"clear set bit {set_idx[-1]}", lambda u, c, a: setbits(u, clear=[set_idx[-1]]))
if unset_idx: upd_fault("participant bit", f"set unset bit {unset_idx[0]}", lambda u, c, a: setbits(u, setb=[unset_idx[0]]))
if unset_idx: upd_fault("participant bit", f"swap: clear {set_idx[5]}, set {unset_idx[-1]}", lambda u, c, a: setbits(u, clear=[set_idx[5]], setb=[unset_idx[-1]]))
# committee keys
def m(u, c, a): c["pubkeys"][set_idx[3]] = c["pubkeys"][set_idx[4]]
upd_fault("committee key", "participant key 3 replaced by a copy of key 4", m)
def m(u, c, a):
    k = bytearray(ssz.hx(c["pubkeys"][set_idx[7]])); k[0] ^= 0x20; c["pubkeys"][set_idx[7]] = "0x" + bytes(k).hex()
upd_fault("committee key", "participant key 7 negated (sign flag)", m)
def m(u, c, a): c["pubkeys"][set_idx[9]] = "0x" + bls381.g1_compress(bls381.pmul(bls381.FP, bls381.G1, 41)).hex()
upd_fault("committee key", "participant key 9 replaced by 41*G1", m)
def m(u, c, a): c["pubkeys"] = state["c0"]["pubkeys"]
upd_fault("committee key", "whole committee of the previous period used", m)
# fork version, genesis root, domain type
for name, ver in (("ELECTRA 0x05000000", "05000000"), ("GLOAS 0x07000000", "07000000"), ("GENESIS 0x00000000", "00000000"), ("0x06000001", "06000001")):
    def m(u, c, a, ver=ver): a["schedule"] = [(0, bytes.fromhex(ver), "planted")]
    upd_fault("fork version", "fork version " + name, m)
def m(u, c, a): a["gvr"] = flip(gvr)
upd_fault("domain", "one bit of the genesis validators root", m)
for dt in ("01000000", "08000000", "09000000"):
    upd_fault("domain", "domain type 0x" + dt, lambda u, c, a: None, domain_type=bytes.fromhex(dt))
# signature
def m(u, c, a): u["sync_aggregate"]["sync_committee_signature"] = flip(u["sync_aggregate"]["sync_committee_signature"])
upd_fault("signature", "one bit of the signature", m)
def m(u, c, a):
    s = bytearray(ssz.hx(u["sync_aggregate"]["sync_committee_signature"])); s[0] ^= 0x20; u["sync_aggregate"]["sync_committee_signature"] = "0x" + bytes(s).hex()
upd_fault("signature", "signature negated (sign flag)", m)
def m(u, c, a): u["sync_aggregate"]["sync_committee_signature"] = fus["lodestar"]["sync_aggregate"]["sync_committee_signature"]
if fus["lodestar"]["attested_header"] != fu["attested_header"]: upd_fault("signature", "signature of the other operator's update (another attested header)", m)
def m(u, c, a): u["sync_aggregate"]["sync_committee_signature"] = "0x" + (bytes([0xc0]) + bytes(95)).hex()
upd_fault("signature", "signature replaced by the point at infinity", m)
# structure: participation, slots
upd_fault("participation", "341 participants", lambda u, c, a: setbits(u, clear=set_idx[341:]))
def m(u, c, a): u["signature_slot"] = u["attested_header"]["beacon"]["slot"]
upd_fault("slots", "signature slot equal to attested slot", m)
def m(u, c, a): a["committee_period"] = p1 - 1
upd_fault("slots", "committee period one less than the signature period", m)
# finality branch and finalized header
for i in range(7):
    def m(u, c, a, i=i): u["finality_branch"][i] = flip(u["finality_branch"][i])
    upd_fault("finality branch", f"one bit of finality branch node {i}", m)
def m(u, c, a): u["finality_branch"] = u["finality_branch"][1:]
upd_fault("finality branch", "finality branch one node short (pre Electra depth)", m)
for fld in ("slot", "proposer_index", "parent_root", "state_root", "body_root"):
    def m(u, c, a, fld=fld):
        h = u["finalized_header"]["beacon"]; h[fld] = str(int(h[fld]) + 1) if fld in ("slot", "proposer_index") else flip(h[fld])
    upd_fault("finalized header", "finalized beacon header field " + fld, m)
for fld in list(fu["finalized_header"]["execution"].keys()):
    def m(u, c, a, fld=fld):
        e = u["finalized_header"]["execution"]; v = e[fld]
        e[fld] = str(int(v) + 1) if not v.startswith("0x") else (flip(v) if len(v) > 2 else "0x00")
    upd_fault("execution header", "finalized execution header field " + fld, m)
for i in range(4):
    def m(u, c, a, i=i): u["finalized_header"]["execution_branch"][i] = flip(u["finalized_header"]["execution_branch"][i])
    upd_fault("execution branch", f"one bit of finalized execution branch node {i}", m)
def m(u, c, a): u["attested_header"]["execution"]["state_root"] = flip(u["attested_header"]["execution"]["state_root"])
upd_fault("execution header", "attested execution header state root", m)
# bootstrap
def bs_fault(name, mut):
    def run():
        b = copy.deepcopy(bs1); t = [T1]; mut(b, t); lc.check_bootstrap(b, t[0])
    plant("bootstrap", name, run)
def m(b, t): t[0] = flip(T1)
bs_fault("one bit of the trusted root", m)
def m(b, t): b["current_sync_committee"]["pubkeys"][100] = b["current_sync_committee"]["pubkeys"][101]
bs_fault("committee key 100 replaced", m)
def m(b, t):
    k = b["current_sync_committee"]["pubkeys"]; k[10], k[11] = k[11], k[10]
if bs1["current_sync_committee"]["pubkeys"][10] != bs1["current_sync_committee"]["pubkeys"][11]: bs_fault("committee keys 10 and 11 swapped", m)
def m(b, t): b["current_sync_committee"]["aggregate_pubkey"] = b["current_sync_committee"]["pubkeys"][0]
bs_fault("aggregate pubkey replaced", m)
for i in range(6):
    def m(b, t, i=i): b["current_sync_committee_branch"][i] = flip(b["current_sync_committee_branch"][i])
    bs_fault(f"one bit of committee branch node {i}", m)
def m(b, t): b["header"]["beacon"]["state_root"] = flip(b["header"]["beacon"]["state_root"])
bs_fault("bootstrap header state root", m)
# next committee in the period update
u0 = upd[state["p0"]]
def nc_fault(name, mut):
    def run():
        u = copy.deepcopy(u0); mut(u)
        lc.check_update(u, state["c0"], state["p0"], gvr, schedule, bls, require_next_committee=True)
    plant("next committee", name, run)
def m(u): u["next_sync_committee"]["pubkeys"][0] = u["next_sync_committee"]["pubkeys"][1]
nc_fault("next committee key 0 replaced", m)
for i in range(6):
    def m(u, i=i): u["next_sync_committee_branch"][i] = flip(u["next_sync_committee_branch"][i])
    nc_fault(f"one bit of next committee branch node {i}", m)

# the fault the signature check alone cannot see: two participant keys swapped inside the committee
def run_swap():
    c = copy.deepcopy(c1); a, b = set_idx[20], set_idx[21]; c["pubkeys"][a], c["pubkeys"][b] = c["pubkeys"][b], c["pubkeys"][a]
    lc.check_update(copy.deepcopy(fu), c, p1, gvr, schedule, bls)
n0 = len(jobs)
try: run_swap(); swap = "accepted"
except lc.Reject as e: swap = "rejected: " + str(e)
for j in jobs[n0:]: j["note"] = "blind spot: two participant keys swapped"
res["blindSpot"] = {"fault": "two participant keys swapped inside the committee passed to the signature check", "signatureCheck": swap,
                    "why": "FastAggregateVerify sums the participating keys, and a sum does not depend on order. The committee root check at the bootstrap rejects the same swap (fault 'committee keys 10 and 11 swapped')."}

planted = len(res["faults"]); caught = sum(1 for f in res["faults"] if f["caught"])
res["faultSummary"] = {"planted": planted, "caught": caught, "reachedPairing": sum(1 for f in res["faults"] if f["reachedPairing"]),
                       "byKind": {k: [sum(1 for f in res["faults"] if f["kind"] == k and f["caught"]), sum(1 for f in res["faults"] if f["kind"] == k)] for k in sorted({f["kind"] for f in res["faults"]})}}
res["ok"] = real_ok and caught == planted and res["finalizedAgreeAcrossOperators"]
res["blsJobs"] = len(jobs); res["keysValidated"] = len(validated)
for s in res["steps"]: s.pop("blsJob", None)
json.dump(res, open(outp, "w"), indent=1); json.dump(jobs, open(jobsp, "w"))
print(json.dumps(res["faultSummary"]), "ok", res["ok"], "signed", json.dumps(res["signed"]))
sys.exit(0 if res["ok"] else 1)
