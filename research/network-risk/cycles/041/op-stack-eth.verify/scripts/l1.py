import sys, json; sys.path.insert(0, __import__('os').path.dirname(__file__)); from vk import *
E1 = "https://ethereum-rpc.publicnode.com"; E2 = "https://rpc.mevblocker.io"
BLK = hex(26532449)
def sel(s): return "0x" + keccak(s.encode())[:4].hex()
def ec(to, sig, args="", url=E1, blk=BLK):
    return call(url, "eth_call", [{"to": to, "data": sel(sig) + args}, blk])
def both(to, sig, args=""):
    a, b = ec(to, sig, args, E1), ec(to, sig, args, E2)
    if a != b: raise SystemExit(f"provider disagreement {sig} {a} {b}")
    return a
def word(x, i=0): return int(x[2 + 64 * i: 2 + 64 * (i + 1)], 16)
def addr(x, i=0): return "0x" + x[2 + 64 * i + 24: 2 + 64 * (i + 1)]
def u256(n): return f"{n:064x}"
