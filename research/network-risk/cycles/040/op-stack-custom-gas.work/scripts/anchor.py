"""Check what an RPC node says about storage against the state root of a block header.

A node can answer eth_getStorageAt with anything. It cannot fake a Merkle proof against a
state root, and it cannot make a second, unrelated provider serve the same header unless the
network really produced it. This tool does both checks, so a storage word used as evidence is
tied to the root the network's consensus signed, not to one node's answer.

Usage:
  anchor.py verify <rpc> <address> <block> <slot> [<slot> ...] [--second <rpc2>]
  anchor.py selftest

verify prints one JSON object: the header fields used, whether the second provider serves the
same block hash and state root, the account proof result, and for each slot the proven value
and whether it equals eth_getStorageAt. Exit status 1 if any check fails.

Only the standard library is used. keccak comes from evm.py in this directory.
"""
import json, ssl, sys, urllib.request
import sys; sys.path.insert(0, "/home/user/v4-core/research/network-risk/tools/opdiff")
from evm import keccak

def rpc(url, method, params, timeout=40):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
        d = json.load(r)
    if "error" in d: raise RuntimeError(f"{method}: {d['error']}")
    return d["result"]

def rlp_decode(b):
    """Decode one RLP item; returns (item, rest). An item is bytes or a list of items."""
    if not b: raise ValueError("empty rlp")
    x = b[0]
    if x < 0x80: return b[:1], b[1:]
    if x < 0xb8:
        n = x - 0x80; return b[1:1 + n], b[1 + n:]
    if x < 0xc0:
        ll = x - 0xb7; n = int.from_bytes(b[1:1 + ll], "big"); return b[1 + ll:1 + ll + n], b[1 + ll + n:]
    if x < 0xf8:
        n = x - 0xc0; body, rest = b[1:1 + n], b[1 + n:]
    else:
        ll = x - 0xf7; n = int.from_bytes(b[1:1 + ll], "big"); body, rest = b[1 + ll:1 + ll + n], b[1 + ll + n:]
    if len(body) != n: raise ValueError("short rlp list")
    out = []
    while body:
        item, body = rlp_decode(body); out.append(item)
    return out, rest

def nibbles(b): return [n for x in b for n in (x >> 4, x & 15)]

def hp_decode(b):
    """Hex-prefix decoding of a leaf or extension path: returns (nibbles, is_leaf)."""
    n = nibbles(b); flag = n[0]
    return (n[1:] if flag & 1 else n[2:]), bool(flag & 2)

def verify_proof(root, key, proof):
    """Walk a Merkle Patricia proof for keccak(key). Returns the stored RLP value, or b'' when the
    proof shows the key is absent. Raises ValueError when the proof does not connect to the root."""
    path = nibbles(keccak(key)); want = root; i = 0
    for depth, raw in enumerate(proof):
        if len(raw) >= 32 or depth == 0:
            if keccak(raw) != want: raise ValueError(f"node {depth}: hash does not match its parent reference")
        elif raw != want: raise ValueError(f"node {depth}: embedded node does not match")
        node, rest = rlp_decode(raw)
        if rest or not isinstance(node, list): raise ValueError(f"node {depth}: not one RLP list")
        if len(node) == 17:
            if i == len(path): return node[16]
            ref = node[path[i]]; i += 1
            if ref == b"": return b""
            want = ref if isinstance(ref, bytes) else None
            if want is None: raise ValueError("inline child nodes are not handled")
        elif len(node) == 2:
            seg, leaf = hp_decode(node[0])
            if path[i:i + len(seg)] != seg:
                return b""  # the path diverges here: proof of absence
            i += len(seg)
            if leaf:
                if i != len(path): raise ValueError("leaf ends before the key does")
                return node[1]
            want = node[1]
        else: raise ValueError(f"node {depth}: {len(node)} items")
    raise ValueError("proof ends before a leaf or an empty branch slot")

def hx(s): return bytes.fromhex(s[2:] if s.startswith("0x") else s)

def verify(url, address, block, slots, second=None):
    out = {"rpc": url, "address": address, "ok": True}
    tag = block if block in ("latest", "finalized", "safe") else hex(int(block, 0))
    head = rpc(url, "eth_getBlockByNumber", [tag, False])
    num, root = head["number"], hx(head["stateRoot"])
    out.update(block=int(num, 16), blockHash=head["hash"], stateRoot=head["stateRoot"],
               client=rpc(url, "web3_clientVersion", []))
    if second:
        try:
            h2 = rpc(second, "eth_getBlockByNumber", [num, False])
            same = bool(h2) and h2["hash"] == head["hash"] and h2["stateRoot"] == head["stateRoot"]
            out["second"] = {"rpc": second, "sameHashAndRoot": same, "client": rpc(second, "web3_clientVersion", [])}
            out["ok"] &= same
        except Exception as e:
            out["second"] = {"rpc": second, "error": str(e)[:200]}; out["ok"] = False
    slot_hex = ["0x" + format(int(s, 0), "064x") for s in slots]
    pr = rpc(url, "eth_getProof", [address, slot_hex, num])
    acct = verify_proof(root, hx(address), [hx(x) for x in pr["accountProof"]])
    if acct == b"": out["account"] = "absent"; out["ok"] = False; return out
    fields, _ = rlp_decode(acct)
    storage_root = fields[2]
    out["account"] = {"proven": True, "nonce": int.from_bytes(fields[0], "big"), "balance": int.from_bytes(fields[1], "big"),
                      "storageRoot": "0x" + storage_root.hex(), "codeHash": "0x" + fields[3].hex()}
    code = hx(rpc(url, "eth_getCode", [address, num]))
    out["account"]["codeMatchesHash"] = keccak(code) == fields[3]; out["ok"] &= out["account"]["codeMatchesHash"]
    out["slots"] = []
    for s, sp in zip(slot_hex, pr["storageProof"]):
        v = verify_proof(storage_root, hx(s), [hx(x) for x in sp["proof"]])
        proven = int.from_bytes(rlp_decode(v)[0], "big") if v else 0
        direct = int(rpc(url, "eth_getStorageAt", [address, s, num]), 16)
        row = {"slot": s, "proven": hex(proven), "getStorageAt": hex(direct), "equal": proven == direct}
        out["ok"] &= row["equal"]; out["slots"].append(row)
    return out

def selftest():
    """Checks of this file itself: a one-leaf trie built by hand, a proof of absence, a planted fault, RLP at its
    length boundaries and the empty trie root fixed by the Ethereum specification. The stronger check is the live
    one: a proof for a real account verified against a header that two unrelated providers serve."""
    def lenb(n): return n.to_bytes(8, "big").lstrip(b"\0")
    def enc(x):
        if isinstance(x, bytes):
            if len(x) == 1 and x[0] < 0x80: return x
            return (bytes([0x80 + len(x)]) if len(x) < 56 else bytes([0xb7 + len(lenb(len(x)))]) + lenb(len(x))) + x
        body = b"".join(enc(i) for i in x)
        return (bytes([0xc0 + len(body)]) if len(body) < 56 else bytes([0xf7 + len(lenb(len(body)))]) + lenb(len(body))) + body
    # a one-leaf secure trie built by hand: root = keccak(rlp([hp(path, leaf), value]))
    key, val = b"\x01" * 20, enc(b"\x2a")
    path = nibbles(keccak(key)); leaf = enc([bytes([0x20]) + bytes(a << 4 | b for a, b in zip(path[0::2], path[1::2])), val])
    root = keccak(leaf)
    assert verify_proof(root, key, [leaf]) == val
    assert rlp_decode(verify_proof(root, key, [leaf]))[0] == b"\x2a"
    assert verify_proof(root, b"\x02" * 20, [leaf]) == b""          # absence
    bad = bytearray(leaf); bad[-1] ^= 1
    try: verify_proof(root, key, [bytes(bad)]); raise SystemExit("planted fault not caught")
    except ValueError: pass
    # RLP round trips at the length boundaries
    for n in (0, 1, 55, 56, 255, 256, 1024):
        b = bytes(range(256)) * 5; b = b[:n]
        assert rlp_decode(enc(b))[0] == b and rlp_decode(enc([b, [b]]))[0] == [b, [b]]
    # the empty trie root of the Ethereum specification
    assert keccak(enc(b"")).hex() == "56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421"
    print("selftest OK")

if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "selftest": selftest(); sys.exit(0)
    if len(sys.argv) < 6 or sys.argv[1] != "verify": print(__doc__); sys.exit(2)
    a = sys.argv[2:]; second = None
    if "--second" in a: i = a.index("--second"); second = a[i + 1]; a = a[:i] + a[i + 2:]
    res = verify(a[0], a[1], a[2], a[3:], second)
    print(json.dumps(res, indent=1)); sys.exit(0 if res["ok"] else 1)
