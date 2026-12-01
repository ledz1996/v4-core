"""Structured operand generators (seeded) used to drive the instrumented kernel ports into their branches."""
import random

W = (1 << 256) - 1
B = 1 << 64


def limb(rng):
    c = rng.random()
    if c < 0.18:
        return 0
    if c < 0.36:
        return B - 1
    if c < 0.46:
        return 1 << rng.randrange(64)
    if c < 0.56:
        return (B - 1) ^ (1 << rng.randrange(64))
    if c < 0.64:
        return rng.randrange(1, 4)
    if c < 0.72:
        return B - rng.randrange(1, 4)
    if c < 0.80:
        return 1 << 63
    if c < 0.86:
        return (1 << 63) - 1
    return rng.getrandbits(64)


def word(rng, nlimbs=None):
    n = rng.randrange(0, 5) if nlimbs is None else nlimbs
    v = 0
    for i in range(n):
        v |= limb(rng) << (64 * i)
    if n and rng.random() < 0.6 and (v >> (64 * (n - 1))) == 0:
        v |= (rng.getrandbits(64) or 1) << (64 * (n - 1))
    if rng.random() < 0.15:
        v = rng.getrandbits(rng.randrange(1, 257))
    return v & W


def bits(rng, lo, hi):
    """uniform bit-length in [lo, hi], random below"""
    k = rng.randrange(lo, hi + 1)
    if k == 0:
        return 0
    c = rng.random()
    if c < 0.2:
        return (1 << k) - 1
    if c < 0.4:
        return 1 << (k - 1)
    if c < 0.5:
        return (1 << (k - 1)) | 1
    return (1 << (k - 1)) | rng.getrandbits(k - 1)
