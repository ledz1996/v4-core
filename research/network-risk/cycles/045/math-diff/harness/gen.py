"""edge-heavy random integer generators (inputs only, no spec logic)"""
import random


def edge_uint(rng, bits=256):
    M = (1 << bits) - 1
    r = rng.random()
    if r < 0.15:
        return rng.choice([0, 1, 2, 3, M, M - 1, M >> 1, (M >> 1) + 1, 1 << (bits - 1)])
    if r < 0.40:
        k = rng.randint(0, bits - 1)
        return ((1 << k) + rng.randint(-3, 3)) & M
    if r < 0.55:
        return (M - rng.randint(0, 1 << rng.randint(0, 64))) & M
    if r < 0.85:
        k = rng.randint(1, bits)
        return rng.getrandbits(k)
    return rng.getrandbits(bits)


def edge_int(rng, bits):
    u = edge_uint(rng, bits)
    return u - (1 << bits) if u >> (bits - 1) else u
