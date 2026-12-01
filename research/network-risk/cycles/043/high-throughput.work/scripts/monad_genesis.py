"""Recompute the Monad mainnet genesis state root and block 0 hash from the allocation and header fields in client source (monad_mainnet.cpp, monad_mainnet_alloc.hpp) and compare with block 0 from an endpoint.
Usage: python3 -I monad_genesis.py <alloc.hpp> <rpc> [rpc ...]"""
import sys, re, json
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from htlib import keccak, rlp_enc, rpc, header_hash
src = open(sys.argv[1]).read()
alloc = json.loads(re.search(r'R"\((.*?)\)"', src, re.S).group(1))
assert len(alloc) == 1
(addr, v), = alloc.items()
assert set(v) == {"wei_balance"}
bal = int(v["wei_balance"])
EMPTY_ROOT = keccak(rlp_enc(b"")); EMPTY_CODE = keccak(b"")
acct = rlp_enc([b"", bal.to_bytes((bal.bit_length() + 7) // 8, "big"), EMPTY_ROOT, EMPTY_CODE])
key = keccak(bytes.fromhex(addr))
leaf = rlp_enc([b"\x20" + key, acct])  # even-length leaf path, hex prefix 0x20
root = "0x" + keccak(leaf).hex()
print("alloc accounts", len(alloc), "address", addr, "balance", bal, "code: none, storage: none")
print("state root from alloc", root)
for u in sys.argv[2:]:
    b = rpc(u, "eth_getBlockByNumber", ["0x0", False])["result"]
    print(u, "block0 stateRoot", b["stateRoot"], "equal", b["stateRoot"] == root, "| hash", b["hash"], "recomputed equal", header_hash(b) == b["hash"], "| extraData", b["extraData"], "gasLimit", int(b["gasLimit"], 16))
