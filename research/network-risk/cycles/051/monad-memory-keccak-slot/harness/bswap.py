# emitter.cpp:2305-2382 big-endian store/load of a 256-bit word:
#  (a) general-reg path: for i in 0..3: movbe [m+8i], gpq[3-i]   (2370-2373)
#  (b) avx path: bswap_to_ymm = vpermq dst, src, 27 ; vpshufb dst, dst, t (2316-2337)
#      followed by vmovups [m], y  (2380)
# Both must place byte k of memory = byte (31-k) of the little-endian value,
# i.e. EVM MSTORE big-endian layout.  Usage: python3 -I bswap.py [--nc perm]
import sys
from z3 import *
NC = sys.argv[sys.argv.index('--nc') + 1] if '--nc' in sys.argv else 'none'
v = BitVec('v', 256)
le = [Extract(8 * i + 7, 8 * i, v) for i in range(32)]      # little-endian bytes
spec = [le[31 - k] for k in range(32)]                        # EVM bytes at m+k
gpq = [Extract(64 * i + 63, 64 * i, v) for i in range(4)]
# (a) movbe stores the byte-swapped qword: memory bytes = BE of the qword
mem_a = []
for i in range(4):
    q = gpq[3 - i]
    mem_a += [Extract(8 * (7 - b) + 7, 8 * (7 - b), q) for b in range(8)]
# (b) vpermq imm8: dst.q[j] = src.q[(imm >> 2j) & 3]
imm = 27 if NC != 'perm' else 30
q = [gpq[(imm >> (2 * j)) & 3] for j in range(4)]
bytes_ = []
for j in range(4):
    bytes_ += [Extract(8 * b + 7, 8 * b, q[j]) for b in range(8)]
# vpshufb per 128-bit lane with table qwords 0x0001020304050607, 0x08090a0b0c0d0e0f
tbl_q = [0x0001020304050607, 0x08090a0b0c0d0e0f] * 2
tbl = []
for t in tbl_q:
    tbl += [(t >> (8 * b)) & 0xff for b in range(8)]
shuf = []
for k in range(32):
    lane = k // 16
    shuf.append(bytes_[lane * 16 + (tbl[k] & 0x0f)])
mem_b = shuf                                                  # vmovups little-endian store
for nm, mem in (('movbe', mem_a), ('bswap_to_ymm', mem_b)):
    s = Solver(); s.add(Or([mem[k] != spec[k] for k in range(32)]))
    print(nm, NC, s.check())
