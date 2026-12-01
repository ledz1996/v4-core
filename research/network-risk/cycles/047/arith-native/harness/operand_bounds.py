"""Operand bounds the src/ sites actually produce for the count/index operands of SHL/SHR/SAR/BYTE/SIGNEXTEND and
for zero divisors / zero moduli: replays the exact reference with an operation log over every selected case, all
256 single-bit inputs of BitMath and a tick sweep.  usage: python3 -I operand_bounds.py"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ref
from run_diff import load_cases

log = []
ref.OPLOG = log
n = 0
for c in load_cases():
    ref.expect(c["sig"], c["args"]); n += 1
for i in range(256):
    for sig in ("mostSignificantBit(uint256)", "leastSignificantBit(uint256)"):
        for x in (1 << i, (1 << i) | 1, ((1 << 256) - 1) >> i, (((1 << 256) - 1) << i) & ((1 << 256) - 1)):
            ref.expect(sig, [x]); n += 1
for t in range(-887272, 887273, 997):
    ref.expect("getSqrtPriceAtTick(int24)", [t]); n += 1
    ref.expect("compress(int24,int24)", [t, 60]); n += 1
ref.OPLOG = None
out = {"probe_calls": n, "kernel_ops": len(log)}
for op in ("shl", "shr", "sar"):
    cs = [a[0] for o, a, r in log if o == op]
    out[op] = {"calls": len(cs), "max_count": max(cs), "count_ge_256": sum(1 for c in cs if c >= 256)}
bs = [a[0] for o, a, r in log if o == "byte"]
out["byte"] = {"calls": len(bs), "max_index": max(bs), "index_ge_32": sum(1 for b in bs if b >= 32)}
ss = [a[0] for o, a, r in log if o == "signextend"]
out["signextend"] = {"calls": len(ss), "indices": sorted(set(ss))}
for op in ("div", "mod", "sdiv", "smod"):
    zs = [a for o, a, r in log if o == op]
    out[op] = {"calls": len(zs), "zero_divisor": sum(1 for a in zs if a[1] == 0)}
mm = [a for o, a, r in log if o == "mulmod"]
out["mulmod"] = {"calls": len(mm), "zero_modulus": sum(1 for a in mm if a[2] == 0),
                 "modulus_max": sum(1 for a in mm if a[2] == (1 << 256) - 1),
                 "modulus_2^96": sum(1 for a in mm if a[2] == 1 << 96), "modulus_2^128": sum(1 for a in mm if a[2] == 1 << 128)}
sd = [a for o, a, r in log if o in ("sdiv", "smod")]
out["sdiv_smod_operand_is_int_min"] = sum(1 for a in sd if (1 << 255) in a)
print(json.dumps(out, indent=1))
json.dump(out, open("../results/operand_bounds.json", "w"), indent=1)
