import sys, json
sys.path.insert(0, sys.argv[1])
from lib import *
out = sys.argv[2]
for name, a in (("xamp", "0xf911a7ec46a2c6fa49193212fe4a2a9b95851c27"), ("xamp_owner", "0x8ceb211a7567cf399e1ee01e6974bf4a13b64c04"), ("ampl", "0xD46bA6D942050d489DBd938a2C909A5d5039A161")):
    c = rpc("publicnode", "eth_getCode", [a, "finalized"]); c2 = rpc("tenderly", "eth_getCode", [a, "finalized"])
    open(f"{out}/code_{name}.hex", "w").write(c)
    print(name, a, (len(c) - 2) // 2, "bytes", "keccak", keccak(h2b(c)).hex(), "same on second endpoint", c == c2)
