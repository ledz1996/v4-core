"""z3: the runtime's value marshalling between the native uint256_t (four little-endian uint64 limbs, limb 0
least significant) and the EVM byte strings it hands to the host, at commit 2690448babbf:

  store_be_as<bytes32_t>(x)  = bit_cast<bytes32_t>(bswap(x))         int.hpp:186-194   TSTORE/TLOAD/SSTORE/SLOAD key,
                                                                                         TSTORE/SSTORE value, CALL value
  bswap(uint256_t)           = {byteswap(x[3]), .., byteswap(x[0])}  uint256.hpp:1009-1016
  load_be<uint256_t>(b32)    = bswap(bit_cast<uint256_t>(b32))       int.hpp:141-145   TLOAD/SLOAD result, SHA3 result
  address_from_uint256(x)                                            transmute.hpp:41-58  CALL address
  `*value_ptr != 0`                                                  call.cpp:209      CALL has_value

EVM: key/value bytes = 32-byte big-endian image of the word; address = low 160 bits, big-endian.
Each lemma is proved for all x (UNSAT of the negation) and re-run with a planted fault that must give SAT.

usage: python3 -I rt_bytes.py [--fault limbs-reversed|address-t0-t2|load-no-bswap]
"""
import sys, json
from z3 import *


def le_bytes(limbs_):
    """bit_cast of a uint256_t (limb array, limb 0 first, each limb stored little-endian) to 32 bytes"""
    out = []
    for l in limbs_:
        out += [Extract(8 * i + 7, 8 * i, l) for i in range(8)]
    return out


def byteswap64(t):
    return Concat(*[Extract(8 * i + 7, 8 * i, t) for i in range(8)])


def limbs(x):
    return [Extract(64 * i + 63, 64 * i, x) for i in range(4)]


def bswap256(x, fault):
    l = limbs(x)
    if fault == "limbs-reversed":           # byteswap each limb but keep limb order: the TSTORE key limb fault
        return [byteswap64(l[0]), byteswap64(l[1]), byteswap64(l[2]), byteswap64(l[3])]
    return [byteswap64(l[3]), byteswap64(l[2]), byteswap64(l[1]), byteswap64(l[0])]


def evm_be(x):
    return [Extract(255 - 8 * i, 248 - 8 * i, x) for i in range(32)]


def store_be_as(x, fault):
    return le_bytes(bswap256(x, fault))


def load_be(bs, fault):
    # bit_cast<uint256_t>(bytes): limb j = little-endian bytes 8j..8j+7
    l = [Concat(*[bs[8 * j + i] for i in reversed(range(8))]) for j in range(4)]
    v = Concat(l[3], l[2], l[1], l[0])
    if fault == "load-no-bswap":
        return v
    nl = [byteswap64(l[3]), byteswap64(l[2]), byteswap64(l[1]), byteswap64(l[0])]     # limbs of bswap(x)
    return Concat(nl[3], nl[2], nl[1], nl[0])


def address_from_uint256(x, fault):
    b = le_bytes(limbs(x))                                  # as_bytes(x)
    t2 = byteswap64(Concat(*b[0:8][::-1]))                  # memcpy(&t2, bytes, 8); bswap
    t1 = byteswap64(Concat(*b[8:16][::-1]))
    t0 = Concat(*b[16:20][::-1])
    t0 = Concat(*[Extract(8 * i + 7, 8 * i, t0) for i in range(4)])   # bswap uint32
    if fault == "address-t0-t2":
        t0, t2 = Extract(31, 0, t2), ZeroExt(32, t0)
    ret = []
    ret += [Extract(8 * i + 7, 8 * i, t0) for i in range(4)]          # memcpy(ret.bytes, &t0, 4)
    ret += [Extract(8 * i + 7, 8 * i, t1) for i in range(8)]
    ret += [Extract(8 * i + 7, 8 * i, t2) for i in range(8)]
    return ret


def prove(name, cond):
    s = Solver()
    s.add(Not(cond))
    r = s.check()
    out = dict(lemma=name, result=str(r))
    if r == sat:
        out["counterexample"] = hex(s.model().eval(X, model_completion=True).as_long())
    return out


X = BitVec("x", 256)


def main():
    fault = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--fault" else None
    res = []
    res.append(prove("store_be_as == EVM big-endian image (TSTORE/SSTORE key and value, CALL value)",
                     And([a == b for a, b in zip(store_be_as(X, fault), evm_be(X))])))
    bs = [BitVec("b%d" % i, 8) for i in range(32)]
    res.append(prove("load_be(bytes) == big-endian integer (TLOAD/SLOAD/SHA3 result)",
                     load_be(bs, fault) == Concat(*bs)))
    res.append(prove("address_from_uint256 == low 160 bits big-endian (CALL address)",
                     And([a == b for a, b in zip(address_from_uint256(X, fault), evm_be(X)[12:])])))
    res.append(prove("has_value: *value_ptr != 0 <=> EVM value != 0 (bytes nonzero)",
                     (X != 0) == Or([b != 0 for b in store_be_as(X, fault)])))
    for r in res:
        print(json.dumps(r))


if __name__ == "__main__":
    main()
