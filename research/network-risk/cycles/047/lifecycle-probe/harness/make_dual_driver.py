#!/usr/bin/env python3
"""cycle 047 / lifecycle-probe: writes a copy of Driver.sol whose token is a network's own native-asset token
contract (the chain's real contract is used, its code is NOT overridden) and that does not mint.
Usage: python3 -I make_dual_driver.py <Driver.sol> <out.sol> <contract name> <token address>"""
import sys
s = open(sys.argv[1]).read()
name, tok = sys.argv[3], sys.argv[4]
a = "MiniToken public constant tok = MiniToken(payable(0x27c3c15628C003D0D243F8620D5240249e4Ffe50));"
assert s.count(a) == 1
s = s.replace(a, "MiniToken public constant tok = MiniToken(payable(%s));" % tok)
a = """        tok.mint(address(pm), 1e21);
        tok.mint(address(this), 1e21);
"""
assert s.count(a) == 1
s = s.replace(a, "")
assert s.count("contract Driver {") == 1
s = s.replace("contract Driver {", "contract %s {" % name)
# keep only the interface, the token interface type and the driver
i = s.index("/// minimal token.")
j = s.index("contract %s {" % name)
s = s[:i] + """interface MiniToken {
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external returns (bool);
}

""" + s[j:]
open(sys.argv[2], "w").write(s)
