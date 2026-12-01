"""ssz.py against ssz_static cases of ethereum/consensus-spec-tests (roots.yaml is the expected hash tree root)."""
import sys, os, json, glob, yaml
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ssz
base, outp = sys.argv[1], sys.argv[2]
fn = {"BeaconBlockHeader": ssz.htr_beacon_header, "ExecutionPayloadHeader": ssz.htr_execution_header,
      "SyncCommittee": ssz.htr_sync_committee, "LightClientHeader": ssz.htr_light_client_header,
      "SigningData": lambda v: ssz.htr_signing_data(v["object_root"], v["domain"]),
      "ForkData": lambda v: ssz.htr_fork_data(v["current_version"], v["genesis_validators_root"])}
res = {"pass": 0, "fail": 0, "byType": {}, "failures": []}
for f in sorted(glob.glob(os.path.join(base, "*/*/*/*/roots.yaml"))):
    fork, t, suite, case = f.split(os.sep)[-5:-1]
    want = yaml.safe_load(open(f))["root"]; v = yaml.safe_load(open(os.path.join(os.path.dirname(f), "value.yaml")))
    try: got = "0x" + fn[t](v).hex()
    except Exception as e: got = "exception " + repr(e)
    ok = got == want
    res["pass" if ok else "fail"] += 1; res["byType"][t] = res["byType"].get(t, 0) + (1 if ok else 0)
    if not ok: res["failures"].append({"case": f, "got": got, "want": want})
res["ok"] = res["fail"] == 0 and res["pass"] > 0
json.dump(res, open(outp, "w"), indent=1); print(json.dumps(res)[:1500]); sys.exit(0 if res["ok"] else 1)
