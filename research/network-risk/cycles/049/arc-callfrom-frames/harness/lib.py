"""cycle 049 / arc-callfrom-frames: shared helpers. Read-only eth_call with state overrides on Arc.

Nothing is deployed, nothing is sent. This checkout's PoolManager runtime (immutable patched to the scratch
address) is placed at a scratch address by state override. No hash or length of that runtime is computed.
"""
import json
import subprocess
import sys

from addrs import PM, TOK, REC, B, A, V, X, MC, MEMO, CF, FACE
from rpc import rpc, set_log

OUT = None  # tree/out directory, set by init()
NAT = 10**12  # one unit of Arc's 6-decimal native face, in 18-decimal native wei
GAS = 29_900_000

T_MARK = 0xD16E5700000001
T_ACT = 0xAC7000000000002
T_VIA = 0x71A000000000003
T_BEG = 0xBE6000000000004
T_END = 0xE2D000000000005
T_CASE = 0xCA5E00000000006
NDIG = 29
DIG = ["lock", "count", "syncedCurrency", "reserves", "delta(A,native)", "delta(A,tok)", "delta(A,face)",
       "delta(B,native)", "delta(B,tok)", "delta(MC,native)", "delta(Memo,native)", "delta(MC,tok)",
       "native(PM)", "native(A)", "native(B)", "face(PM)", "face(A)", "tok(PM)", "tok(A)", "tok(B)",
       "claim(A,native)", "claim(A,tok)", "claim(B,native)", "claim(B,tok)", "allowance(A,B,tok)",
       "operator(A,B)", "rec.n", "rec.last", "claim(A,face)"]


def init(out_dir, raw_log):
    global OUT
    OUT = out_dir
    set_log(raw_log)


def art(path, out=None):
    return json.load(open((out or OUT) + "/" + path))


def runtime(path, self_addr=None, out=None):
    """deployed bytecode of an artifact; 32-byte immutables (the manager's own address) patched to self_addr"""
    a = art(path, out)
    code = bytearray.fromhex(a["deployedBytecode"]["object"][2:])
    n = 0
    for _, places in a["deployedBytecode"].get("immutableReferences", {}).items():
        for pl in places:
            assert pl["length"] == 32 and self_addr is not None
            code[pl["start"]:pl["start"] + 32] = bytes(12) + bytes.fromhex(self_addr[2:])
            n += 1
    return "0x" + code.hex(), n


def sel(path, sig, out=None):
    return art(path, out)["methodIdentifiers"][sig]


def cast(*args):
    return subprocess.run(["cast"] + list(args), check=True, capture_output=True, text=True).stdout.strip()


def word(v):
    if isinstance(v, str):
        v = int(v, 16)
    return "%064x" % (v % (1 << 256))


def words(hexstr):
    h = hexstr[2:]
    return [int(h[i:i + 64], 16) for i in range(0, len(h), 64)]


def enc_bytes_array_uint(progs, u):
    """abi.encode(bytes[] progs, uint256 u)"""
    head = word(64) + word(u)
    n = len(progs)
    offs, tails, cur = [], [], 32 * n
    for p in progs:
        offs.append(cur)
        padded = p + bytes((-len(p)) % 32)
        tails.append(word(len(p)) + padded.hex())
        cur += 32 + len(padded)
    return head + word(n) + "".join(word(o) for o in offs) + "".join(tails)


def enc_uint_array_uint(ids, u):
    return word(64) + word(u) + word(len(ids)) + "".join(word(i) for i in ids)


def dec_uint_array(hexstr):
    w = words(hexstr)
    assert w[0] == 32, w[:2]
    n = w[1]
    assert len(w) >= 2 + n
    return w[2:2 + n]


# ---------------------------------------------------------------------------------------------- assembler
def be(v, n):
    return int(v).to_bytes(n, "big")


SIMPLE = {"sync": 0x01, "settle": 0x02, "take": 0x03, "mint": 0x04, "burn": 0x05, "clear": 0x06, "toksend": 0x07,
          "xfer": 0x08, "approve": 0x09, "oper": 0x0a, "rec": 0x0b, "unlock": 0x0c, "tokmint": 0x0d, "poke": 0x0e,
          "child": 0x0f, "xferfrom": 0x10}


def asm_op(node, compact=False):
    k = node[0]
    if k == "sync":
        return bytes([1, node[1]])
    if k == "settle":
        return bytes([2]) + be(node[1], 16)
    if k == "take":
        return bytes([3, node[1], node[2]]) + be(node[3], 16)
    if k in ("mint", "burn", "clear", "xfer", "approve", "xferfrom"):
        return bytes([SIMPLE[k], node[1]]) + be(node[2], 16)
    if k in ("toksend", "tokmint"):
        return bytes([SIMPLE[k]]) + be(node[1], 16)
    if k == "oper":
        return bytes([0x0a, node[1]])
    if k == "rec":
        return bytes([0x0b])
    if k in ("unlock", "child"):
        inner = asm(node[1], compact)
        return bytes([SIMPLE[k]]) + be(len(inner), 2) + inner
    if k == "poke":
        return bytes([0x0e]) + be(node[1], 32) + be(node[2], 32)
    raise ValueError(k)


def asm(prog, compact=False):
    """compact (digest hashes instead of digests) is a per-frame flag in the driver; a compact program gets the
    flag at the start of every nested frame as well"""
    compact = compact or is_compact(prog)
    out = bytes([0x22]) if compact and not is_compact(prog) else b""
    for node in prog:
        k = node[0]
        if k == "fin":
            out += bytes([0x20]) + be(node[1], 4) + be(node[2], 4)
        elif k == "revp":
            out += bytes([0x21])
        elif k == "compact":
            out += bytes([0x22])
        elif k == "mark":
            out += bytes([0x23]) + be(node[1], 2)
        elif k == "invalid":
            out += bytes([0x24])
        elif k == "revert":
            out += bytes([0x25])
        elif k == "setstatic":
            inner = asm(node[1], compact)
            out += bytes([0x26]) + be(len(inner), 2) + inner
        elif k == "via":
            out += bytes([0x30, node[1]]) + be(node[2], 4) + asm_op(node[3], compact)
        elif k == "staticself":
            inner = asm(node[2], compact)
            out += bytes([0x31]) + be(node[1], 4) + be(len(inner), 2) + inner
        elif k == "limit":
            out += bytes([0x32]) + be(node[1], 4) + asm_op(node[2], compact)
        else:
            out += asm_op(node, compact)
    return out


def is_compact(prog):
    return any(n[0] == "compact" for n in prog)


# ---------------------------------------------------------------------------------------------- records
def parse(w, i, compact):
    """parse records of one frame starting at w[i]; returns (items, next index). Stops at T_END or T_CASE."""
    items = []
    while i < len(w):
        t = w[i]
        if t == T_END:
            return items, i + 1
        if t == T_CASE:
            return items, i
        if t == T_MARK:
            if compact:
                items.append({"k": "mark", "id": w[i + 1], "d": [w[i + 2]]})
                i += 3
            else:
                items.append({"k": "mark", "id": w[i + 1], "d": w[i + 2:i + 2 + NDIG]})
                i += 2 + NDIG
        elif t == T_ACT:
            it = {"k": "act", "op": w[i + 1], "ok": w[i + 2], "head": w[i + 3], "child": None}
            i += 4
            if i < len(w) and w[i] == T_BEG:
                it["child"], i = parse(w, i + 1, compact)
            items.append(it)
        elif t == T_VIA:
            it = {"k": "via", "entry": w[i + 1], "gas": w[i + 2], "ok": w[i + 3], "success": w[i + 4],
                  "len": w[i + 5], "head": w[i + 6], "child": None}
            i += 7
            if i < len(w) and w[i] == T_BEG:
                it["child"], i = parse(w, i + 1, compact)
            items.append(it)
        else:
            raise ValueError("unexpected word %x at %d" % (t, i))
    return items, i


def parse_cases(w, compacts):
    """top-level output of runMany -> list of {ok, len, items}"""
    cases, i = [], 0
    while i < len(w):
        assert w[i] == T_CASE, hex(w[i])
        idx, ok, ln = w[i + 1], w[i + 2], w[i + 3]
        i += 4
        items = None
        if i < len(w) and w[i] == T_BEG:
            items, i = parse(w, i + 1, compacts[idx])
        cases.append({"ok": ok, "len": ln, "items": items})
    return cases


def flat_marks(items, out=None):
    out = [] if out is None else out
    for it in items or []:
        if it["k"] == "mark":
            out.append((it["id"], tuple(it["d"])))
        elif it.get("child"):
            flat_marks(it["child"], out)
    return out


def flat(items, kind, out=None):
    out = [] if out is None else out
    for it in items or []:
        if it["k"] == kind:
            out.append(it)
        if it.get("child"):
            flat(it["child"], kind, out)
    return out


def via_ok(rec):
    return rec["ok"] == 1 and rec["success"] == 1


def local_rule(items, path="", viol=None, seen=None):
    """a failed VIA, or a failed direct unlock/child, must sit between two equal marks (same frame)"""
    viol = [] if viol is None else viol
    seen = [0, 0] if seen is None else seen  # failed frames checked, of which VIA
    for n, it in enumerate(items or []):
        failed = (it["k"] == "via" and not via_ok(it)) or (it["k"] == "act" and it["op"] in (0x0c, 0x0f) and it["ok"] == 0)
        if failed:
            before = items[n - 1] if n > 0 else None
            m = n + 1
            # negative control only: pm.poke calls (op 0x0e) placed right after the failed frame stand for
            # state the failed frame would have left behind; they belong to the frame under test
            while m < len(items) and items[m]["k"] == "act" and items[m]["op"] == 0x0e:
                m += 1
            after = items[m] if m < len(items) else None
            if before and after and before["k"] == "mark" and after["k"] == "mark":
                seen[0] += 1
                seen[1] += it["k"] == "via"
                if before["d"] != after["d"]:
                    diff = [(DIG[x] if len(before["d"]) == NDIG else "hash", before["d"][x], after["d"][x])
                            for x in range(len(before["d"])) if before["d"][x] != after["d"][x]]
                    viol.append({"at": path + "/%d" % n, "kind": it["k"], "diff": diff})
        if it.get("child"):
            local_rule(it["child"], path + "/%d" % n, viol, seen)
    return viol, seen


def twin(prog, recs):
    """the same program with every CallFrom route removed: a VIA that reported success becomes the direct call of
    the same op, a VIA that reported failure becomes nothing. Frames whose records were lost are kept as is."""
    out, ri = [], 0
    recs = recs or []

    def nxt():
        nonlocal ri
        r = recs[ri] if ri < len(recs) else None
        ri += 1
        return r

    def twin_op(node, rec):
        if node[0] in ("unlock", "child") and rec is not None and rec.get("child") is not None:
            return (node[0], twin(node[1], rec["child"]))
        return node

    for node in prog:
        k = node[0]
        if k == "mark":
            nxt()
            out.append(node)
        elif k in ("fin", "revp", "compact", "invalid", "revert", "setstatic"):
            out.append(node)
        elif k == "via":
            r = nxt()
            if r is not None and via_ok(r):
                out.append(twin_op(node[3], r))
        elif k == "limit":
            r = nxt()
            out.append(("limit", node[1], twin_op(node[2], r)))
        elif k == "staticself":
            nxt()
            out.append(node)
        else:
            r = nxt()
            out.append(twin_op(node, r))
    return out


def has_via(prog):
    for node in prog:
        if node[0] == "via":
            return True
        if node[0] == "limit" and node[2][0] in ("unlock", "child") and has_via(node[2][1]):
            return True
        if node[0] in ("unlock", "child", "setstatic") and has_via(node[1]):
            return True
        if node[0] == "staticself" and has_via(node[2]):
            return True
    return False


# ---------------------------------------------------------------------------------------------- overrides
_codes = {}


def codes(out=None, pm_out=None):
    key = (out, pm_out)
    if key not in _codes:
        pm_code, npatch = runtime("PoolManager.sol/PoolManager.json", PM, pm_out or out)
        assert npatch >= 1
        _codes[key] = {
            "pm": pm_code,
            "driver": runtime("Driver.sol/Driver.json", None, out)[0],
            "tok": runtime("Driver.sol/MiniToken.json", None, out)[0],
            "rec": runtime("Driver.sol/Rec.json", None, out)[0],
            "x": runtime("Identity.sol/IdentityX.json", None, out)[0],
            "fwd": runtime("Identity.sol/Fwd.json", None, out)[0],
            "evilmc": runtime("Identity.sol/EvilMC.json", None, out)[0],
        }
    return _codes[key]


def driver_overrides(pm_out=None, pm_native=1000 * NAT, a_native=10**21, designator=False, extra=None):
    c = codes(None, pm_out)
    over = {
        PM: {"code": c["pm"], "balance": hex(pm_native)},
        TOK: {"code": c["tok"]},
        REC: {"code": c["rec"]},
        A: {"code": c["driver"], "balance": hex(a_native)},
        B: {"balance": "0x0"},
    }
    if designator:
        # EIP-7702 form: the EOA carries a delegation designator to the driver code at another scratch address
        impl = "0x" + "d7" * 20
        over[A]["code"] = "0xef0100" + impl[2:]
        over[impl] = {"code": c["driver"]}
    if extra:
        over.update(extra)
    return over


def run_many(progs, block, pm_out=None, cap=None, tag=None, designator=False, extra=None, gas=GAS):
    """progs: list of program trees. Returns (cases, raw answer)"""
    import os
    designator = designator or os.environ.get("ARC_7702") == "1"
    bins = [asm(p) for p in progs]
    compacts = [is_compact(p) for p in progs]
    if cap is None:
        cap = 200 + sum(900 if not c else 200 for c in compacts)
    data = "0x" + sel("Driver.sol/Driver.json", "runMany(bytes[],uint256)") + enc_bytes_array_uint(bins, cap)
    ans = rpc("eth_call", [{"from": A, "to": A, "data": data, "gas": hex(gas)}, block,
                           driver_overrides(pm_out, designator=designator, extra=extra)], tag=tag)
    if "result" not in ans:
        return None, ans
    w = dec_uint_array(ans["result"])
    return parse_cases(w, compacts), ans


def chunks(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


def head_text(h):
    b = h.to_bytes(32, "big")
    try:
        s = b.rstrip(b"\x00").decode("ascii")
        if s and all(32 <= ord(ch) < 127 for ch in s):
            return s
    except Exception:
        pass
    return "0x%064x" % h
