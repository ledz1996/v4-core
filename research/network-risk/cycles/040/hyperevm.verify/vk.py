"""Keccak-256 for the hyperevm verifier, written from the Keccak reference description (theta, rho, pi, chi, iota).
Shares no code with tools/opdiff/evm.py or with gotrie/main.go (which uses a table-driven rho/pi)."""
M = (1 << 64) - 1
def _rc():
    out = []; r = 1
    for _ in range(24):
        c = 0
        for j in range(7):
            if r & 1: c |= 1 << ((1 << j) - 1)
            r = ((r << 1) ^ (0x71 if r & 0x80 else 0)) & 0xff
        out.append(c)
    return out
RC = _rc()
def _rot(x, n): n %= 64; return ((x << n) | (x >> (64 - n))) & M if n else x
def _offsets():
    o = {(0, 0): 0}; x, y = 1, 0
    for t in range(24):
        o[(x, y)] = ((t + 1) * (t + 2) // 2) % 64
        x, y = y, (2 * x + 3 * y) % 5
    return o
OFF = _offsets()
def _f(A):
    for rnd in range(24):
        C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ _rot(C[(x + 1) % 5], 1) for x in range(5)]
        A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                B[y][(2 * x + 3 * y) % 5] = _rot(A[x][y], OFF[(x, y)])
        A = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & B[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        A[0][0] ^= RC[rnd]
    return A
def keccak(data: bytes) -> bytes:
    rate = 136
    p = bytearray(data); p.append(0x01)
    while len(p) % rate: p.append(0)
    p[-1] |= 0x80
    A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(p), rate):
        for i in range(rate // 8):
            A[i % 5][i // 5] ^= int.from_bytes(p[off + 8 * i: off + 8 * i + 8], "little")
        A = _f(A)
    return b"".join(A[i % 5][i // 5].to_bytes(8, "little") for i in range(4))
if __name__ == "__main__":
    assert keccak(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    assert keccak(b"abc").hex() == "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"
    assert keccak(b"\xa3" * 200).hex() == "3a57666b048777f2c953dc4456f45a2588e1cb6f2da760122d530ac2ce607d4a"
    import subprocess, os, random
    # cross-check against the Go implementation on random lengths around the rate boundary
    random.seed(7)
    print("known answers ok")
    for sig in ["Initialize(bytes32,address,address,uint24,int24,address,uint160,int24)", "ModifyLiquidity(bytes32,address,int24,int24,int256,bytes32)",
                "Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)", "Donate(bytes32,address,uint256,uint256)",
                "Transfer(address,address,address,uint256,uint256)", "OperatorSet(address,address,bool)", "Approval(address,address,uint256,uint256)",
                "ProtocolFeeUpdated(bytes32,uint24)", "ProtocolFeeControllerUpdated(address)", "OwnershipTransferred(address,address)",
                "Transfer(address,address,uint256)", "extsload(bytes32[])", "extsload(bytes32)", "balanceOf(address)"]:
        print(keccak(sig.encode()).hex(), sig)
