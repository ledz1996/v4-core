"""Where do the signed LT/GT executions that change a result sit in the runtime? In-memory only."""
import sys, os, json, inspect, types, collections
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, "..", "established-l1.work"); sys.path.insert(0, W)
import verify, sevm
src = inspect.getsource(sevm)
o10 = "elif op == 0x10: a = pop(); b = pop(); push(1 if a < b else 0)"; o11 = "elif op == 0x11: a = pop(); b = pop(); push(1 if a > b else 0)"
src2 = src.replace(o10, "elif op == 0x10: a = pop(); b = pop(); _t = 1 if a < b else 0; _f = 1 if sgn(a) < sgn(b) else 0; (VH.__setitem__(pc, VH.get(pc, 0) + 1) if _t != _f else None); push(_f)")
src2 = src2.replace(o11, "elif op == 0x11: a = pop(); b = pop(); _t = 1 if a > b else 0; _f = 1 if sgn(a) > sgn(b) else 0; (VH.__setitem__(pc, VH.get(pc, 0) + 1) if _t != _f else None); push(_f)")
f = types.ModuleType("sevm_faulty"); f.__dict__["VH"] = {}; exec(compile(src2, "mem", "exec"), f.__dict__)
verify.STEP_LIMIT = 1_200_000
res = json.load(open(os.path.join(HERE, "out", "step3_fault.json")))
tot = collections.Counter(); caught = collections.Counter()
for cid, b in res["byChain"].items():
    for mfile in b["missed"]:
        f.VH.clear(); verify.sevm = f
        try: r = verify.verify(os.path.join(W, mfile["file"]))
        finally: verify.sevm = sevm
        for pc, n in f.VH.items(): tot[pc] += n
        code = bytes.fromhex(json.load(open(os.path.join(W, mfile["file"])))["code"][2:])
out = []
for pc, n in tot.most_common(12):
    out.append(dict(pc=pc, executionsInMissedTransitions=n, op=hex(code[pc]), before=code[max(0, pc - 14):pc].hex(), after=code[pc + 1:pc + 10].hex()))
    print(out[-1])
json.dump(out, open(os.path.join(HERE, "out", "step3_where.json"), "w"), indent=1)
