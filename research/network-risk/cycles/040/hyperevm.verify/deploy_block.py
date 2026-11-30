import sys; sys.path.insert(0, sys.path[0])
from vrpc import *
head = int(call("hyperlend", "eth_blockNumber", []), 16)
lo, hi = 1, head
while lo < hi:
    mid = (lo + hi) // 2
    c = call("hyperlend", "eth_getCode", [PM, hex(mid)])
    if len(c) > 2: hi = mid
    else: lo = mid + 1
print("first block with code (hyperlend):", lo)
for h in ("purroof", "drpc"):
    print(h, len(call(h, "eth_getCode", [PM, hex(lo)])), len(call(h, "eth_getCode", [PM, hex(lo-1)])))
