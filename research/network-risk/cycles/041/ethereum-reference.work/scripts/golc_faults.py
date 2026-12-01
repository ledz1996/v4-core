"""Plant faults in the inputs of the Go verifier (build/bin/golc) and check that it refuses each.
  golc_faults.py <work dir> <tag> <out json>"""
import sys, os, json, copy, subprocess, tempfile
work, tag, outp = sys.argv[1:4]
T1 = open(os.path.join(work, "raw/roots.txt")).read().split()[0]
bs = json.load(open(os.path.join(work, "raw/bootstrap-15769760-publicnode.json"))); fu = json.load(open(os.path.join(work, f"raw/fu-publicnode-{tag}.json")))
def flip(h):
    b = bytearray.fromhex(h[2:]); b[len(b) // 2] ^= 1; return "0x" + b.hex()
def run(root, b, f):
    d = tempfile.mkdtemp(dir=os.path.join(work, "build")); pb, pf = os.path.join(d, "b.json"), os.path.join(d, "f.json")
    json.dump(b, open(pb, "w")); json.dump(f, open(pf, "w"))
    r = json.loads(subprocess.run([os.path.join(work, "build/bin/golc"), root, pb, "-", pf], capture_output=True, text=True).stdout)
    return r
rows = []; base = run(T1, bs, fu); assert base["ok"], base
def plant(name, mut):
    b, f, root = copy.deepcopy(bs), copy.deepcopy(fu), [T1]; mut(b["data"], f["data"], root)
    r = run(root[0], b, f); rows.append({"fault": name, "caught": not r["ok"], "fail": r.get("fail")}); print(rows[-1])
def m(b, f, r): f["attested_header"]["beacon"]["slot"] = str(int(f["attested_header"]["beacon"]["slot"]) - 1)
plant("attested slot minus one", m)
def m(b, f, r): f["finalized_header"]["execution"]["state_root"] = flip(f["finalized_header"]["execution"]["state_root"])
plant("finalized execution state root one bit", m)
def m(b, f, r): f["finalized_header"]["execution"]["block_hash"] = flip(f["finalized_header"]["execution"]["block_hash"])
plant("finalized execution block hash one bit", m)
def m(b, f, r): f["finality_branch"][3] = flip(f["finality_branch"][3])
plant("finality branch node 3 one bit", m)
def m(b, f, r):
    x = bytearray.fromhex(f["sync_aggregate"]["sync_committee_bits"][2:]); i = next(i for i in range(64) if x[i]); x[i] &= x[i] - 1; f["sync_aggregate"]["sync_committee_bits"] = "0x" + x.hex()
plant("one participant bit cleared", m)
def m(b, f, r): f["sync_aggregate"]["sync_committee_signature"] = flip(f["sync_aggregate"]["sync_committee_signature"])
plant("signature one bit", m)
def m(b, f, r): r[0] = flip(T1)
plant("trusted root one bit", m)
def m(b, f, r):
    k = b["current_sync_committee"]["pubkeys"]; k[10], k[11] = k[11], k[10]
plant("committee keys 10 and 11 swapped", m)
def m(b, f, r): b["current_sync_committee_branch"][2] = flip(b["current_sync_committee_branch"][2])
plant("committee branch node 2 one bit", m)
def m(b, f, r): f["signature_slot"] = str(int(f["signature_slot"]) + 8192)
plant("signature slot moved to the next period", m)
res = {"planted": len(rows), "caught": sum(r["caught"] for r in rows), "rows": rows}
json.dump(res, open(outp, "w"), indent=1); print(res["planted"], res["caught"]); sys.exit(0 if res["planted"] == res["caught"] else 1)
