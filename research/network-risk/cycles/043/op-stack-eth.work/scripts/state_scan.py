"""Current-state scan. For one chain at its finalized block: fetch the code and the EIP-1967 implementation slot of
the whole 0x4200 predeploy namespace, every genesis account, the precompile range, the fork-added system addresses and
(Unichain) the 0x4300 and 0x1f984 namespaces; follow implementation pointers; scan every distinct code.
usage: python3 -I scripts/state_scan.py <chainId> [url-index]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
from evmscan import scan, disasm, strip_metadata

cid = int(sys.argv[1]); c = CHAINS[cid]
url = c["rpc"][int(sys.argv[2]) if len(sys.argv) > 2 else 0]
IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
NAMES = {8453: "base", 130: "unichain", 480: "worldchain", 57073: "ink", 1868: "soneium"}

def A(n): return "0x" + n.to_bytes(20, "big").hex()
addrs = {}
def add(a, why):
    a = a.lower()
    if not a.startswith("0x"): a = "0x" + a
    a = "0x" + a[2:].rjust(40, "0")
    addrs.setdefault(a, why)

for i in range(2048): add(A((0x42 << 152) + i), "predeploy namespace 0x4200..0000-07ff")
for i in range(0x400): add(A(i), "precompile range 0x00-0x3ff")
g = json.load(open(os.path.join(RAW, "genesis", NAMES[cid] + ".json")))
for a in g["alloc"]: add(a, "genesis allocation")
for a, why in [("0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000", "LegacyERC20ETH address"),
               ("0xdeaddeaddeaddeaddeaddeaddeaddeaddead0001", "L1 info depositor"),
               ("0x000f3df6d732807ef1319fb7b8bb8522d0beac02", "EIP-4788"), ("0x0000f90827f1c53a10cb7a02335b175320002935", "EIP-2935"),
               ("0x00000961ef480eb55e80d19ad83579a64c007002", "EIP-7002"), ("0x0000bbddc7ce488642fb579f8b00f3a590007251", "EIP-7251"),
               ("0x00000000219ab540356cbb839cbe05303d7705fa", "deposit contract address"),
               ("0xfffffffffffffffffffffffffffffffffffffffe", "system caller"),
               ("0x4e59b44847b379578588920ca78fbf26c0b4956c", "deterministic deployer"),
               ("0x13b0d85ccb8bf860b6b79af3029fca081ae9bef2", "create2Deployer"),
               (c["pm"], "PoolManager")]:
    add(a, why)
nuts = os.path.join(W, "dl", "git", "optimism", "op-core", "nuts", "state")
for f in ["jovian_state.json", "karst_state.json", "lagoon_state.json", "lagoon_multichain_state.json"]:
    for a in json.load(open(os.path.join(nuts, f))): add(a, "address in op-core/nuts/state/" + f)
if cid == 130:
    for i in range(256):
        add(A((0x43 << 152) + i), "Unichain 0x4300 namespace"); add(A((0x1f984 << 140) + i), "Unichain 0x1f984 namespace")
        add(A(int("4300c0d3c0d3c0d3c0d3c0d3c0d3c0d3c0d30000", 16) + i), "Unichain 0x4300c0d3 implementations")
for i in range(64): add(A(int("c0d3c0d3c0d3c0d3c0d3c0d3c0d3c0d3c0d30000", 16) + i), "genesis implementation namespace 0xc0d3, first 64")

fb = rpc(url, "eth_getBlockByNumber", ["finalized", False])
blk = fb["number"]
assert b2h(header_hash(fb)) == fb["hash"]
print(cid, "block", int(blk, 16), fb["hash"], "addresses", len(addrs), flush=True)

BATCH = {8453: 20, 130: 10, 480: 100, 57073: 10, 1868: 10}[cid]
PAUSE = {8453: 1.1, 130: 0.3, 480: 0.1, 57073: 1.0, 1868: 1.0}[cid]
def batched(calls, n=None):
    n = n or BATCH
    out = []
    for i in range(0, len(calls), n):
        time.sleep(PAUSE)
        for attempt in range(6):
            try:
                rs = rpc_batch(url, calls[i:i + n])
                if any("error" in r for r in rs): raise IOError(str([r["error"] for r in rs if "error" in r][:1]))
                out += [r["result"] for r in rs]; break
            except Exception as e:
                if attempt == 5: raise
                time.sleep(5 + 5 * attempt)
    return out

codes, info = {}, {}
todo = list(addrs)
rounds = 0
while todo and rounds < 4:
    rounds += 1
    cs = batched([("eth_getCode", [a, blk]) for a in todo])
    with_code = []
    for a, code in zip(todo, cs):
        b = h2b(code)
        info[a] = {"why": addrs[a], "codeLen": len(b), "codeHash": b2h(keccak(b)) if b else None}
        if b:
            codes[info[a]["codeHash"]] = b; with_code.append(a)
    sl = batched([("eth_getStorageAt", [a, IMPL, blk]) for a in with_code])
    nxt = []
    for a, s in zip(with_code, sl):
        impl = "0x" + s[-40:]
        if int(s, 16):
            info[a]["implementation"] = impl
            if impl not in addrs:
                addrs[impl] = "implementation of " + a; nxt.append(impl)
    # ERC-1167 / EIP-7702 style pointers and hard-coded delegate targets: PUSH20 before DELEGATECALL in short codes
    for a in with_code:
        b = codes[info[a]["codeHash"]]
        if len(b) <= 100:
            for (_, op, arg) in disasm(b):
                if op == 0x73 and b2h(arg) not in addrs:
                    addrs[b2h(arg)] = "PUSH20 target in short code of " + a; nxt.append(b2h(arg))
    todo = nxt
    print("  round", rounds, "with code", len(with_code), "new", len(nxt), flush=True)

scans = {}
for h, b in codes.items():
    s = scan(b)
    ops = disasm(strip_metadata(b))
    s["push4"] = sorted({arg.hex() for (_, op, arg) in ops if op == 0x63})[:400]
    scans[h] = s
os.makedirs(os.path.join(RAW, "code", str(cid)), exist_ok=True)
for h, b in codes.items():
    open(os.path.join(RAW, "code", str(cid), h + ".hex"), "w").write(b.hex())
gen = {("0x" + a.lower().replace("0x", "").rjust(40, "0")): keccak(h2b(v.get("code") or "0x")) for a, v in g["alloc"].items() if v.get("code")}
changed = [a for a, h in gen.items() if info.get(a, {}).get("codeHash") != b2h(h)]
res = {"chainId": cid, "url": url, "block": int(blk, 16), "blockHash": fb["hash"], "stateRoot": fb["stateRoot"],
       "addressesQueried": len(info), "withCode": sum(1 for v in info.values() if v["codeLen"]), "distinctCodes": len(codes),
       "genesisCodeChanged": changed,
       "info": {a: v for a, v in info.items() if v["codeLen"]}, "scans": scans}
save(f"state_scan_{cid}.json", res)
byh = {}
for a, v in info.items():
    if v["codeLen"]: byh.setdefault(v["codeHash"], []).append(a)
print("  queried", len(info), "with code", res["withCode"], "distinct codes", len(codes), "genesis code changed:", changed)
for h, s in scans.items():
    if s["hasBALANCE"] or s["hasBalanceOfSelector"] or s["rawBytesBalanceOf"]:
        al = byh[h]
        print("  ", al[0] if len(al) == 1 else f"{al[0]} (+{len(al)-1})", "len", s["len"], "sel", s["hasBalanceOfSelector"], "raw", s["rawBytesBalanceOf"],
              "BALANCE", s["hasBALANCE"], "SELFBAL", s["hasSELFBALANCE"], "|", info[al[0]]["why"][:60])
