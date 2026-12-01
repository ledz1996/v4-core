"""planted faults for the local negative controls. usage: python3 -I make_mutants.py <tree> <M501|MPACK>"""
import sys
tree, m = sys.argv[1], sys.argv[2]
p = tree + "/src/libraries/Pool.sol"
s = open(p).read()
if m == "M501":
    old = "            } else if (tickCurrent >= tickUpper) {"
    new = "            } else if (tickCurrent > tickUpper) {"
elif m == "MPACK":
    old = "                    shl(128, liquidityNet)"
    new = "                    shl(127, liquidityNet)"
assert s.count(old) == 1, "pattern"
open(p, "w").write(s.replace(old, new))
print(m, "applied to", p)
