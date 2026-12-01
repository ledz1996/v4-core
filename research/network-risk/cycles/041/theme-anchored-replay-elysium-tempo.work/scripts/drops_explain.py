"""For each dropped SSTORE that faults041.py did not catch, say whether the dropped write wrote the slot's proven
pre-state value (a no-op write that no post-state check can see). Usage: drops_explain.py <faults.json> <capture dir> <out.json>"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sevm, verify
d = json.load(open(sys.argv[1])); res = []
orig = sevm.Machine.__init__
for m in d["structural"][2]["missed"]:
    f = os.path.join(sys.argv[2], m["file"]); probe = {}
    def gi(self, *a, _o=orig, **k): _o(self, *a, **k); self.drop_sstore = (); probe["m"] = self
    sevm.Machine.__init__ = gi; verify.verify(f); sevm.Machine.__init__ = orig
    mm = probe["m"]; k, v = mm.sstore_seq[m["index"]]
    cap = json.load(open(f)); pre = {int(sp["key"], 16): int(sp["value"], 16) for sp in cap["pre"]["proof"]["storageProof"]}
    res.append(dict(m, writesPreStateValue=pre.get(k) == v, finalEqualsPre=mm.written.get(k) == pre.get(k)))
out = {"missed": len(res), "explainedAsNoOpOrOverwritten": sum(1 for r in res if r["writesPreStateValue"] or r["slotWrittenAgainLater"] or r["valueAlreadyThere"]), "rows": res}
json.dump(out, open(sys.argv[3], "w"), indent=1); print(out["missed"], out["explainedAsNoOpOrOverwritten"])
