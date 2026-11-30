"""Step 3: one fault of the verifier's choosing, planted in an in-memory copy of the researcher's interpreter
(sevm.py), then their own transition check (verify.verify) is run on their saved captures.

Fault: LT and GT compare their operands as signed two's complement numbers. The result is wrong exactly when
one operand is at or above 2^255 and the other is below. It is not among the researcher's 18 models (they
made SLT and SGT unsigned; this is the mirror on the unsigned pair). Nothing on disk is changed: the module
source is read, edited as a string and executed as a new module object; bytecode caching is off.

usage: step3_fault.py [max files per chain]
"""
import sys, os, json, inspect, types, time
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(HERE, "..", "established-l1.work")
sys.path.insert(0, W)
import verify, sevm

src = inspect.getsource(sevm)
o10 = "elif op == 0x10: a = pop(); b = pop(); push(1 if a < b else 0)"
o11 = "elif op == 0x11: a = pop(); b = pop(); push(1 if a > b else 0)"
assert src.count(o10) == 1 and src.count(o11) == 1
src2 = src.replace(o10, "elif op == 0x10: a = pop(); b = pop(); _t = 1 if a < b else 0; _f = 1 if sgn(a) < sgn(b) else 0; VHITS[0] += (_t != _f); push(_f)")
src2 = src2.replace(o11, "elif op == 0x11: a = pop(); b = pop(); _t = 1 if a > b else 0; _f = 1 if sgn(a) > sgn(b) else 0; VHITS[0] += (_t != _f); push(_f)")
faulty = types.ModuleType("sevm_faulty"); faulty.__dict__["VHITS"] = [0]
exec(compile(src2, "sevm_faulty(in memory)", "exec"), faulty.__dict__)
clean = sevm
verify.STEP_LIMIT = 1_200_000
cap_n = int(sys.argv[1]) if len(sys.argv) > 1 else 10 ** 9
res = {"fault": "LT and GT compare as signed", "byChain": {}}
t0 = time.time()
for cid in (137, 56, 43114):
    b = res["byChain"][str(cid)] = dict(transitions=0, cleanOk=0, exposed=0, caught=0, executionsChanged=0, missed=[], failKinds={})
    n = 0
    for l in open(os.path.join(W, "out", f"verify_{cid}.jsonl")):
        d = json.loads(l)
        if not d.get("ok"): continue
        n += 1
        if n > cap_n: break
        p = os.path.join(W, d["file"])
        b["transitions"] += 1
        if n <= 3:  # baseline on a few: the unmodified interpreter still closes them
            verify.sevm = clean
            b["cleanOk"] += 1 if verify.verify(p)["ok"] else 0
        verify.sevm = faulty; faulty.VHITS[0] = 0
        try: r = verify.verify(p)
        except Exception as e: r = {"ok": False, "fail": "uncaught " + type(e).__name__ + ": " + str(e)[:80]}
        finally: verify.sevm = clean
        if faulty.VHITS[0]:
            b["exposed"] += 1; b["executionsChanged"] += faulty.VHITS[0]
            if not r["ok"]:
                b["caught"] += 1; k = (r.get("fail") or r.get("incomplete") or "?")[:60]; b["failKinds"][k] = b["failKinds"].get(k, 0) + 1
            elif len(b["missed"]) < 8: b["missed"].append({"file": d["file"], "executionsChanged": faulty.VHITS[0]})
        elif not r["ok"]:
            b.setdefault("failedWithoutExposure", 0); b["failedWithoutExposure"] += 1
    print(cid, json.dumps({k: v for k, v in b.items() if k != "failKinds"}), round(time.time() - t0), flush=True)
json.dump(res, open(os.path.join(HERE, "out", "step3_fault.json"), "w"), indent=1)
print(json.dumps(res, indent=1))
