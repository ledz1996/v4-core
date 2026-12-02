"""cycle 051 / arc-callfrom-transient-rollback (from cycle 050 clib.py, read in full; adds op settletake): runner helpers (assembler, record parser, eth_call with state overrides).

Adapted from cycle 049 harness/lib.py + step2.py (read in full as an untrusted draft). Changes: own scratch addresses,
VIA records carry gasAfter (8 words), only full digests (no compact mode), 1 request/s RPC with stop on 429, raw word
arrays kept per case so that the independent judge can re-parse them.

Nothing is deployed, nothing is sent. This checkout's PoolManager runtime (immutable patched to the scratch address)
is placed at a scratch address by state override. No hash or length of that runtime is computed or recorded.
"""
import json

from addrs import PM, TOK, REC, B, A, MC, MEMO, CF, FACE  # noqa: F401
from rpc import rpc, set_log, RateLimited  # noqa: F401

NAT = 10**12
GAS = 29_900_000
T_MARK, T_ACT, T_VIA, T_BEG, T_END, T_CASE = (0xD16E5700000001, 0xAC7000000000002, 0x71A000000000003,
                                              0xBE6000000000004, 0xE2D000000000005, 0xCA5E00000000006)
NDIG = 29
OUT = None


def init(out_dir, raw_log):
    global OUT
    OUT = out_dir
    set_log(raw_log)


def art(path, out=None):
    return json.load(open((out or OUT) + "/" + path))


def runtime(path, self_addr=None, out=None):
    a = art(path, out)
    code = bytearray.fromhex(a["deployedBytecode"]["object"][2:])
    n = 0
    for _, places in a["deployedBytecode"].get("immutableReferences", {}).items():
        for pl in places:
            assert pl["length"] == 32 and self_addr is not None
            code[pl["start"]:pl["start"] + 32] = bytes(12) + bytes.fromhex(self_addr[2:])
            n += 1
    return "0x" + code.hex(), n


def word(v):
    return "%064x" % (v % (1 << 256))


def enc_bytes_array_uint(progs, u):
    head = word(64) + word(u)
    offs, tails, cur = [], [], 32 * len(progs)
    for p in progs:
        offs.append(cur)
        padded = p + bytes((-len(p)) % 32)
        tails.append(word(len(p)) + padded.hex())
        cur += 32 + len(padded)
    return head + word(len(progs)) + "".join(word(o) for o in offs) + "".join(tails)


def dec_uint_array(h):
    h = h[2:]
    w = [int(h[i:i + 64], 16) for i in range(0, len(h), 64)]
    assert w[0] == 32
    return w[2:2 + w[1]]


def be(v, n):
    return int(v).to_bytes(n, "big")


SIMPLE = {"mint": 4, "burn": 5, "clear": 6, "xfer": 8, "approve": 9, "xferfrom": 0x10}


def asm_op(node):
    k = node[0]
    if k == "sync":
        return bytes([1, node[1]])
    if k == "settle":
        return bytes([2]) + be(node[1], 16)
    if k == "take":
        return bytes([3, node[1], node[2]]) + be(node[3], 16)
    if k in SIMPLE:
        return bytes([SIMPLE[k], node[1]]) + be(node[2], 16)
    if k == "toksend":
        return bytes([7]) + be(node[1], 16)
    if k == "tokmint":
        return bytes([0x0d]) + be(node[1], 16)
    if k in ("unlock", "child"):
        inner = asm(node[1])
        return bytes([0x0c if k == "unlock" else 0x0f]) + be(len(inner), 2) + inner
    if k == "settletake":
        return bytes([0x11, node[1]])
    if k == "poke":
        return bytes([0x0e]) + be(node[1], 32) + be(node[2], 32)
    raise ValueError(k)


def asm(prog):
    out = b""
    for node in prog:
        k = node[0]
        if k == "fin":
            out += bytes([0x20]) + be(node[1], 4) + be(node[2], 4)
        elif k == "mark":
            out += bytes([0x23]) + be(node[1], 2)
        elif k == "invalid":
            out += bytes([0x24])
        elif k == "revert":
            out += bytes([0x25])
        elif k == "via":
            out += bytes([0x30, node[1]]) + be(node[2], 4) + asm_op(node[3])
        elif k == "limit":
            out += bytes([0x32]) + be(node[1], 4) + asm_op(node[2])
        else:
            out += asm_op(node)
    return out


def parse(w, i):
    items = []
    while i < len(w):
        t = w[i]
        if t == T_END:
            return items, i + 1
        if t == T_CASE:
            return items, i
        if t == T_MARK:
            items.append({"k": "mark", "id": w[i + 1], "d": w[i + 2:i + 2 + NDIG]})
            i += 2 + NDIG
        elif t == T_ACT:
            it = {"k": "act", "op": w[i + 1], "ok": w[i + 2], "head": w[i + 3], "child": None}
            i += 4
            if i < len(w) and w[i] == T_BEG:
                it["child"], i = parse(w, i + 1)
            items.append(it)
        elif t == T_VIA:
            it = {"k": "via", "entry": w[i + 1], "gas": w[i + 2], "ok": w[i + 3], "success": w[i + 4],
                  "len": w[i + 5], "head": w[i + 6], "gasAfter": w[i + 7], "child": None}
            i += 8
            if i < len(w) and w[i] == T_BEG:
                it["child"], i = parse(w, i + 1)
            items.append(it)
        else:
            raise ValueError("unexpected word %x at %d" % (t, i))
    return items, i


def split_cases(w):
    """top-level runMany output -> list of (ok, len, raw words of the case's records or None)"""
    out, i = [], 0
    while i < len(w):
        assert w[i] == T_CASE
        ok, ln = w[i + 2], w[i + 3]
        i += 4
        raw = None
        if i < len(w) and w[i] == T_BEG:
            j = i + 1
            _, j2 = parse(w, j)
            raw = w[j:j2 - 1]
            i = j2
        out.append({"ok": ok, "len": ln, "raw": raw})
    return out


_codes = {}


def codes(pm_out=None):
    if pm_out not in _codes:
        pm_code, npatch = runtime("PoolManager.sol/PoolManager.json", PM, pm_out or OUT)
        assert npatch >= 1
        _codes[pm_out] = {"pm": pm_code, "driver": runtime("Driver.sol/Driver.json")[0],
                          "tok": runtime("Driver.sol/MiniToken.json")[0], "rec": runtime("Driver.sol/Rec.json")[0]}
    return _codes[pm_out]


def overrides(pm_out=None):
    c = codes(pm_out)
    return {PM: {"code": c["pm"], "balance": hex(1000 * NAT)}, TOK: {"code": c["tok"]}, REC: {"code": c["rec"]},
            A: {"code": c["driver"], "balance": hex(10**21)}, B: {"balance": "0x0"}}


def run_many(progs, block, pm_out=None, tag=None):
    bins = [asm(p) for p in progs]
    cap = 200 + 600 * len(progs)
    sel = art("Driver.sol/Driver.json")["methodIdentifiers"]["runMany(bytes[],uint256)"]
    data = "0x" + sel + enc_bytes_array_uint(bins, cap)
    ans = rpc("eth_call", [{"from": A, "to": A, "data": data, "gas": hex(GAS)}, block, overrides(pm_out)], tag=tag)
    if "result" not in ans:
        return None, ans
    return split_cases(dec_uint_array(ans["result"])), ans


def via_ok(rec):
    return rec["ok"] == 1 and rec["success"] == 1


def twin_limited(prog, items):
    """the same program with each CallFrom route removed: a route that reported success becomes the same op under
    the route's gas cap, a route that reported failure becomes nothing (step2.py twin_limited, pokes included)"""
    out, ri = [], 0
    items = items or []

    def nxt():
        nonlocal ri
        r = items[ri] if ri < len(items) else None
        ri += 1
        return r

    def twin_op(node, rec):
        if node[0] in ("unlock", "child") and rec is not None and rec.get("child") is not None:
            return (node[0], twin_limited(node[1], rec["child"]))
        return node

    drop_pokes = False
    for node in prog:
        k = node[0]
        if k == "poke" and drop_pokes:
            nxt()  # negative control: pokes right after a failed route stand for what that frame left behind
            continue
        drop_pokes = False
        if k == "mark":
            nxt()
            out.append(node)
        elif k in ("fin", "invalid", "revert"):
            out.append(node)
        elif k == "via":
            r = nxt()
            if r is not None and via_ok(r):
                out.append(("limit", node[2], twin_op(node[3], r)))
            else:
                drop_pokes = True
        elif k == "limit":
            r = nxt()
            out.append(("limit", node[1], twin_op(node[2], r)))
        else:
            r = nxt()
            out.append(twin_op(node, r))
    return out


def chunks(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]
