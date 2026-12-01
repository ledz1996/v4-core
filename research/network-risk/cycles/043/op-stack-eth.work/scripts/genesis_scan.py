"""For each chain: recompute the genesis state root from the allocation, hash the block 0 header, compare with block 0 served by the chain,
and scan every genesis account that has code for the balanceOf selector and the BALANCE opcode.
usage: python3 -I scripts/genesis_scan.py   (reads raw/genesis/*.json, writes raw/genesis_scan.json)"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
from evmscan import scan

def trie_root(items):
    """items: dict path-bytes -> value-bytes (already RLP where needed). Returns root hash."""
    kv = sorted((tuple(n for b in k for n in (b >> 4, b & 15)), v) for k, v in items.items())
    if not kv:
        return EMPTY_ROOT
    node = build(kv, 0)
    enc = rlp_encode(node)
    return keccak(enc)

def hp(nibs, leaf):
    flag = 2 if leaf else 0
    if len(nibs) % 2:
        pre = [flag + 1] + list(nibs)
    else:
        pre = [flag, 0] + list(nibs)
    return bytes((pre[i] << 4) | pre[i + 1] for i in range(0, len(pre), 2))

def ref(node):
    enc = rlp_encode(node)
    return node if len(enc) < 32 else keccak(enc)

def build(kv, depth):
    if len(kv) == 1:
        k, v = kv[0]
        return [hp(k[depth:], True), v]
    # common prefix
    first, last = kv[0][0], kv[-1][0]
    cp = depth
    while cp < len(first) and first[cp] == last[cp]:
        cp += 1
    if cp > depth:
        return [hp(first[depth:cp], False), ref(build(kv, cp))]
    branch = [b""] * 17
    i = 0
    while i < len(kv):
        nib = kv[i][0][depth]
        j = i
        while j < len(kv) and kv[j][0][depth] == nib:
            j += 1
        branch[nib] = ref(build(kv[i:j], depth + 1))
        i = j
    return branch

def num(x):
    if x is None: return 0
    if isinstance(x, int): return x
    return int(x, 16) if x.startswith("0x") else int(x)

NAMES = {"base": 8453, "unichain": 130, "worldchain": 480, "ink": 57073, "soneium": 1868}
res = {}
for name, cid in NAMES.items():
    g = json.load(open(os.path.join(RAW, "genesis", name + ".json")))
    accts, coded = {}, []
    for a, v in g["alloc"].items():
        addr = h2b(a.rjust(40, "0") if not a.startswith("0x") else a)
        code = h2b(v.get("code", "0x") or "0x")
        st = {}
        for sk, sv in (v.get("storage") or {}).items():
            val = int(sv, 16)
            if val:
                st[keccak(h2b(sk).rjust(32, b"\0"))] = rlp_encode(int_b(val))
        sroot = trie_root(st)
        acc = rlp_encode([int_b(num(v.get("nonce"))), int_b(num(v.get("balance"))), sroot, keccak(code)])
        accts[keccak(addr)] = acc
        if code:
            s = scan(code)
            s.update({"address": b2h(addr), "codeHash": b2h(keccak(code)), "balance": num(v.get("balance")), "storageSlots": len(st)})
            coded.append(s)
    root = trie_root(accts)
    url = CHAINS[cid]["rpc"][0]
    b0 = rpc(url, "eth_getBlockByNumber", ["0x0", False])
    save(f"block0_{cid}.json", b0)
    hh = header_hash(b0)
    faces = [c for c in coded if c["hasBalanceOfSelector"] and c["hasBALANCE"]]
    bal_only = [c for c in coded if c["hasBALANCE"] and not c["hasBalanceOfSelector"]]
    sel_only = [c for c in coded if c["hasBalanceOfSelector"] and not c["hasBALANCE"]]
    distinct = {}
    for c in coded:
        distinct.setdefault(c["codeHash"], []).append(c["address"])
    res[cid] = {
        "name": name, "accounts": len(accts), "accountsWithCode": len(coded), "distinctCodes": len(distinct),
        "withBalance": sum(1 for v in g["alloc"].values() if num(v.get("balance"))),
        "totalBalanceWei": str(sum(num(v.get("balance")) for v in g["alloc"].values())),
        "computedStateRoot": b2h(root), "block0StateRoot": b0["stateRoot"], "stateRootMatches": b2h(root) == b0["stateRoot"],
        "block0HashRecomputed": b2h(hh), "block0HashServed": b0["hash"], "headerHashMatches": b2h(hh) == b0["hash"],
        "block0Number": b0["number"],
        "codeWithBalanceOfSelectorAndBALANCE": faces,
        "codeWithBALANCEOnly": bal_only,
        "codeWithBalanceOfSelectorOnly": sel_only,
        "codeByHash": {h: (a if len(a) <= 4 else [a[0], a[-1], f"{len(a)} addresses"]) for h, a in distinct.items()},
        "allCoded": coded,
    }
    r = res[cid]
    print(cid, name, "accounts", r["accounts"], "coded", r["accountsWithCode"], "distinct", r["distinctCodes"],
          "rootOK", r["stateRootMatches"], "hashOK", r["headerHashMatches"], "block0", b0["number"], b0["hash"])
    print("  selector+BALANCE:", [(c["address"], c["len"]) for c in faces])
    print("  BALANCE only:", [(c["address"], c["len"]) for c in bal_only])
    print("  selector only:", [(c["address"], c["len"]) for c in sel_only])
save("genesis_scan.json", res)
