"""Port of Emitter::RoData (emitter.cpp:303-466, emitter.hpp:108-124) and a randomized check that every Mem it
hands out still reads back the bytes that were added, after any later sequence of add32 / add96 / add16 / add8 /
add4 calls.  Literal operands of ADD/SUB/AND/OR/XOR (unbounded limbs, AVX right operand), the literal arguments
of TSTORE/TLOAD/SLOAD/SSTORE/CALL/KECCAK256 (RuntimeImpl::call_impl -> add_literal) and mov_literal_to_ymm's
4/8/16-byte loads all come from here.

usage: python3 -I rodata_check.py [--fault partial-start-0|no-align] [--seed N] [--n N]
"""
import sys, random, json


class RoData:
    def __init__(self, fault=None):
        self.data = []                       # list of bytearray(32)
        self.sub = {32: {}, 96: {}, 16: {}, 8: {}, 4: {}}
        self.partial_index = 0
        self.partial_sub_index = 0 if fault == "partial-start-0" else 32     # emitter.hpp:119-120
        self.fault = fault

    def add32(self, x):                      # 334
        a = bytes(x)
        nxt = len(self.data) << 5
        if a not in self.sub[32]:
            self.sub[32][a] = nxt
            self.data.append(bytearray(a))
        return self.sub[32][a]

    def add96(self, x0, x1, x2, line_offset):   # 355
        a = bytes(x0) + bytes(x1) + bytes(x2)
        if a not in self.sub[96]:
            if ((len(self.data) << 5) & 63) != line_offset:
                self.data.append(bytearray(32))
            self.sub[96][a] = len(self.data) << 5
            for c in (x0, x1, x2):
                self.data.append(bytearray(c))
        return self.sub[96][a]

    def add(self, x):                        # 429
        n = len(x)
        align = min(8, n) if self.fault != "no-align" else 1
        am = align - 1
        npi = self.partial_index
        npsi = self.partial_sub_index + ((align - (self.partial_sub_index & am)) & am)
        if npsi > 32 - n:
            npi = len(self.data)
            npsi = 0
        off = (npi << 5) + npsi
        key = bytes(x)
        if key not in self.sub[n]:
            self.sub[n][key] = off
            if npsi == 0:
                self.data.append(bytearray(32))
            self.data[npi][npsi:npsi + n] = key
            self.partial_index = npi
            self.partial_sub_index = npsi + n
        return self.sub[n][key]

    def read(self, off, n):
        out = bytearray()
        for i in range(n):
            o = off + i
            out.append(self.data[o >> 5][o & 31])
        return bytes(out)


def rnd_bytes(r, n):
    k = r.random()
    if k < 0.3:
        return bytes(r.choice([0, 0xff, 1]) for _ in range(n))
    return bytes(r.randrange(256) for _ in range(n))


def run(seed, n, fault):
    r = random.Random(seed)
    bad = 0
    total = 0
    for t in range(n):
        ro = RoData(fault)
        handed = []
        for _ in range(r.randrange(1, 40)):
            k = r.choice([32, 32, 96, 16, 8, 8, 4, 4])
            if k == 96:
                xs = [rnd_bytes(r, 32) for _ in range(3)]
                off = ro.add96(*xs, r.choice([0, 32]))
                handed.append((off, b"".join(xs)))
                if ((off & 63) not in (0, 32)):
                    bad += 1
            elif k == 32:
                x = rnd_bytes(r, 32)
                handed.append((ro.add32(x), x))
            else:
                x = rnd_bytes(r, k)
                off = ro.add(x)
                handed.append((off, x))
                if off % min(8, k):
                    bad += 1                 # misaligned 4/8/16-byte constant
            if k == 32 and handed[-1][0] % 32:
                bad += 1
        for off, x in handed:
            total += 1
            if ro.read(off, len(x)) != x:
                bad += 1
    return dict(seed=seed, programs=n, reads=total, bad=bad, fault=fault)


if __name__ == "__main__":
    fault = sys.argv[sys.argv.index("--fault") + 1] if "--fault" in sys.argv else None
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 50
    n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 20000
    print(json.dumps(run(seed, n, fault)))
