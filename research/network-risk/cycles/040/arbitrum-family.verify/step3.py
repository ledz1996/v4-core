"""Step 3: faults of kinds the researcher did not plant (they planted single opcode changes), put
into an in-memory copy of replay.wasm, then judged by the researcher's own comparison
(scripts/wasmdis.py Module.norm and same) against their go1.25.9 build of uint256.
Nothing in the researcher's directory is written."""
import sys, json, random, copy
sys.dont_write_bytecode = True   # leave no cache files in the researcher's directory
WORK = "../arbitrum-family.work"
sys.path.insert(0, WORK + "/scripts")
import wasmdis
from wasm_read import uleb
from gopcln import sleb
R = random.Random(4003)
A = wasmdis.Module(WORK + "/dl/cv61/replay.wasm"); B = wasmdis.Module(WORK + "/build/u256-compiler-go1.25.9.wasm")
orig = bytes(A.b)
pre = "github.com/holiman/uint256."
names = sorted(n for n in A.byname if n.startswith(pre) and n in B.byname)
# baseline: all equal
base = sum(1 for n in names if wasmdis.same(A.norm(A.byname[n][0]), B.norm(B.byname[n][0]))[0])
print("baseline equal", base, "of", len(names), "data_lo", hex(A.data_lo), hex(B.data_lo))
def sites(n):
    """(offset, opcode, raw immediate bytes) for each instruction of function n in replay.wasm"""
    idx = A.byname[n][0]; s, e = A.bodies[idx]; b = orig
    nl, i = uleb(b, s)
    for _ in range(nl): c, i = uleb(b, i); i += 1
    starts = []; ins = wasmdis.decode(b, i, e, starts)
    return [(starts[k], ins[k][0], ins[k][1], (starts[k + 1] if k + 1 < len(starts) else e)) for k in range(len(ins))]
def enc_sleb_fixed(v, n):
    """signed LEB of v in exactly n bytes, or None"""
    out = []
    for k in range(n):
        byte = v & 0x7f; v >>= 7
        last = k == n - 1
        if last:
            if not ((v == 0 and not byte & 0x40) or (v == -1 and byte & 0x40)): return None
            out.append(byte)
        else: out.append(byte | 0x80)
    return bytes(out)
def enc_uleb_fixed(v, n):
    out = []
    for k in range(n):
        byte = v & 0x7f; v >>= 7
        out.append(byte | (0x80 if k < n - 1 else 0))
    return bytes(out) if v == 0 else None
focus = [pre + "(*Int)." + x for x in ("MulMod", "AddMod", "Div", "Mod", "SDiv", "SMod", "Exp", "ExtendSign", "SRsh", "Lsh", "Rsh", "Byte", "Mul", "Lt", "Slt", "reduce4")] + [pre + x for x in ("umul", "udivrem", "udivremKnuth", "Reciprocal", "udivrem2by1")]
rows = []
def judge(kind, n, off, new, note):
    mb = bytearray(orig); old = bytes(mb[off:off + len(new)]); 
    if old == new: return
    mb[off:off + len(new)] = new
    A.b = bytes(mb)
    try:
        ok, soft, diff = wasmdis.same(A.norm(A.byname[n][0]), B.norm(B.byname[n][0])); caught = not ok
    except Exception as e:
        caught = True; diff = "decode error " + str(e)[:60]
    A.b = orig
    rows.append({"kind": kind, "function": n.split("/")[-1], "offset": off, "old": old.hex(), "new": bytes(new).hex(), "note": note, "caught": caught})
census = {"addrLikeConsts": 0, "addrLikeValues": {}}
for n in names:
    for off, op, imm, end in sites(n):
        if op in (0x41, 0x42) and A.data_lo <= imm[0] < 0x10000000 and not (op == 0x42 and (imm[0] >> 16) >= 0x1000):
            census["addrLikeConsts"] += 1; census["addrLikeValues"].setdefault(n.split("/")[-1], []).append(imm[0])
for n in focus:
    if n not in A.byname or n not in B.byname: continue
    S = sites(n)
    def pick(pred, k=2):
        c = [x for x in S if pred(x)]; R.shuffle(c); return c[:k]
    # K1 constant in the address-like range moved to another address-like value (wrong static word)
    for off, op, imm, end in pick(lambda x: x[1] in (0x41, 0x42) and A.data_lo <= x[2][0] < 0x10000000 and not (x[1] == 0x42 and (x[2][0] >> 16) >= 0x1000), 3):
        for d in (8, 4096, -64):
            new = enc_sleb_fixed(imm[0] + d, end - off - 1)
            if new and A.data_lo <= imm[0] + d < 0x10000000: judge("K1 address-like constant changed", n, off + 1, new, f"{imm[0]} -> {imm[0] + d}"); break
    # K2 a small arithmetic constant pushed into the address-like range is not possible at equal length; instead change a small constant by one
    for off, op, imm, end in pick(lambda x: x[1] == 0x42 and 0 < x[2][0] < 64 and x[3] - x[0] == 2):
        judge("K2 small i64 constant minus one", n, off + 1, bytes([imm[0] - 1]), f"{imm[0]} -> {imm[0] - 1}")
    # K3 load or store offset immediate plus 8
    for off, op, imm, end in pick(lambda x: 0x28 <= x[1] <= 0x3e and x[2][1] + 8 < 128 and x[2][1] < 120 and x[3] - x[0] == 3):
        judge("K3 memory offset plus 8", n, off + 2, bytes([imm[1] + 8]), f"offset {imm[1]} -> {imm[1] + 8}")
    # K4 local index changed
    for off, op, imm, end in pick(lambda x: x[1] in (0x20, 0x21, 0x22) and 0 < x[2][0] < 100 and x[3] - x[0] == 2):
        judge("K4 local index changed", n, off + 1, bytes([imm[0] - 1]), f"local {imm[0]} -> {imm[0] - 1}")
    # K5 branch depth changed
    for off, op, imm, end in pick(lambda x: x[1] in (0x0c, 0x0d) and x[2][0] >= 1 and x[3] - x[0] == 2):
        judge("K5 branch depth changed", n, off + 1, bytes([imm[0] - 1]), f"depth {imm[0]} -> {imm[0] - 1}")
    # K6 call target moved to the next function index
    for off, op, imm, end in pick(lambda x: x[1] == 0x10):
        new = enc_uleb_fixed(imm[0] + 1, end - off - 1)
        if new: judge("K6 call target plus one", n, off + 1, new, f"{A.names.get(imm[0] - A.nimp)} -> {A.names.get(imm[0] + 1 - A.nimp)}")
    # K7 return address constant: resume point (low 16 bits) plus one
    for off, op, imm, end in pick(lambda x: x[1] == 0x42 and (x[2][0] >> 16) >= 0x1000 and 0 <= (x[2][0] >> 16) - 0x1000 < A.nfunc):
        new = enc_sleb_fixed(imm[0] + 1, end - off - 1)
        if new: judge("K7 return address resume point plus one", n, off + 1, new, f"{imm[0]:#x} -> {imm[0] + 1:#x}")
    # K8 br_table entry changed
    for off, op, imm, end in pick(lambda x: x[1] == 0x0e and len(x[2]) > 2, 1):
        b = bytearray(orig[off:end]); 
        # the entries are single byte LEBs when small: change the second entry
        nn, j = uleb(orig, off + 1)
        if all(v < 127 for v in imm): judge("K8 br_table entry changed", n, j + 1, bytes([imm[1] ^ 1]), f"entry 1: {imm[1]} -> {imm[1] ^ 1}")
# K9 static data changed (not a body at all): one byte of a data segment that the bodies' address constants point into
#     is judged by comparing every uint256 body again.
if census["addrLikeConsts"]:
    fn = next(iter(census["addrLikeValues"])); addr = census["addrLikeValues"][fn][0]
    rows.append({"kind": "K9 byte of static data at an address a body names", "function": fn, "offset": None, "old": None, "new": None,
                 "note": f"address {addr}: the comparison reads code bodies only, so data content is outside it", "caught": False, "byConstruction": True})
from collections import Counter
c = Counter((r["kind"], r["caught"]) for r in rows)
summary = {}
for (k, cg), v in sorted(c.items()): summary.setdefault(k, {"caught": 0, "missed": 0})["caught" if cg else "missed"] += v
json.dump({"seed": 4003, "baselineEqual": base, "functions": len(names), "census": {"addrLikeConsts": census["addrLikeConsts"], "byFunction": {k: len(v) for k, v in census["addrLikeValues"].items()}, "sample": {k: v[:6] for k, v in list(census["addrLikeValues"].items())[:12]}},
           "summary": summary, "rows": rows}, open("out/step3_faults.json", "w"), indent=1)
print(json.dumps(summary, indent=1)); print("address-like constants in uint256 bodies:", census["addrLikeConsts"], {k: len(v) for k, v in census["addrLikeValues"].items()})
for r in rows:
    if not r["caught"]: print("MISSED", r["kind"], r["function"], r["note"])
