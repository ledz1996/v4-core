"""cycle 051 / arc-callfrom-transient-rollback: program shapes.

S1  route = unlock{burn(T,a); take(T,A,a); sync(T); fin n burnTo}: on success it leaves syncedCurrency = T and
    reserves = R - a (R = 4000 token units held by the manager after SETUP, a = 1000).
B3  route = unlock{burn(native,100e12); take(native,A,100e12); fin n burnTo}  (cycle 049/050 shape)
S2  route = PM.sync(T) under the route cap G.
S3  after every route, in the same program: unlock{settle(); take(T, A, credit)} (op settletake), then mark 3, then
    the cycle 050 TAIL. Rule C: the credit must be 0.
Pokes (negative control only, planted tree2 manager): pm.poke(slot, value) right after the route, before mark 2.
"""
from clib import NAT

TOKEN_UNITS_R = 4000
A_AMT = 1000

CURRENCY_SLOT = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9   # CurrencyReserves.sol:13
RESERVES_OF_SLOT = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95  # CurrencyReserves.sol:11

SETUP = [("tokmint", 10**6),
         ("unlock", [("sync", 0), ("settle", 5000 * NAT), ("mint", 0, 5000 * NAT),
                     ("sync", 1), ("toksend", TOKEN_UNITS_R), ("settle", 0), ("mint", 1, TOKEN_UNITS_R)])]
S3 = [("unlock", [("mark", 5), ("settletake", 1), ("mark", 6)]), ("mark", 3)]
TAIL = [("mark", 900),
        ("unlock", [("mark", 901), ("burn", 0, 10 * NAT), ("take", 0, 0, 10 * NAT), ("mark", 904)]),
        ("mark", 902), ("take", 0, 0, 1), ("mark", 903)]


def route_op(shape, n=0, bt=0):
    if shape == "S1":
        return ("unlock", [("burn", 1, A_AMT), ("take", 1, 0, A_AMT), ("sync", 1), ("fin", n, bt)])
    if shape == "B3":
        return ("unlock", [("burn", 0, 100 * NAT), ("take", 0, 0, 100 * NAT), ("fin", n, bt)])
    if shape == "S2":
        return ("sync", 1)
    raise ValueError(shape)


def prog(shape, entry, g, n=0, bt=0, pokes=()):
    body = [("mark", 1), ("via", entry, g, route_op(shape, n, bt))]
    return SETUP + body + [("poke", s, v) for s, v in pokes] + [("mark", 2)] + S3 + TAIL
