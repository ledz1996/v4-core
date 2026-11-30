"""Resolve PoolManager storage slots to their meaning from the keccak preimages seen in PoolManager frames.
Layout read from the source of this repository: Owned.owner (slot 0, lib/solmate/src/auth/Owned.sol:15),
protocolFeesAccrued (1) and protocolFeeController (2) (src/ProtocolFees.sol:21,24), isOperator (3), balanceOf (4),
allowance (5) (src/ERC6909.sol:15-19), _pools (6) (src/PoolManager.sol:93). Pool.State (src/libraries/Pool.sol:83-91):
slot0 +0, feeGrowthGlobal0X128 +1, feeGrowthGlobal1X128 +2, liquidity +3, ticks +4, tickBitmap +5, positions +6."""
import sys
sys.path.insert(0, 'scripts')
from keccak import keccak256
class Resolver:
    def __init__(self, preimages):
        self.h = {}
        for p in preimages:
            b = bytes.fromhex(p[2:] if p.startswith('0x') else p)
            self.h[int.from_bytes(keccak256(b), 'big')] = b
        self.poolkey = {}
        for hv, b in self.h.items():
            if len(b) == 160: self.poolkey[hv] = b
    def top(self, s):
        """mapping element at slot s -> (key bytes, base slot int) or None"""
        b = self.h.get(s)
        if b is not None and len(b) == 64: return b[:32], int.from_bytes(b[32:], 'big')
        return None
    def resolve(self, s):
        if s == 0: return ('owner',)
        if s == 2: return ('protocolFeeController',)
        for off in range(0, 4):
            t = self.top(s - off)
            if t is None: continue
            key, base = t
            if base == 6: return (['slot0', 'feeGrowthGlobal0', 'feeGrowthGlobal1', 'liquidity'][off], key.hex())
            if base == 1 and off == 0: return ('protocolFeesAccrued', key.hex())
            if off == 0:
                o = self.top(base)
                if o and o[1] == 4: return ('erc6909Balance', o[0].hex()[24:], key.hex())
                if o and o[1] == 3: return ('isOperator', o[0].hex()[24:], key.hex()[24:])
                if o:
                    oo = self.top(o[1])
                    if oo and oo[1] == 5: return ('allowance', oo[0].hex()[24:], o[0].hex()[24:], key.hex())
            # pool sub-mappings
            for k, name in ((4, 'tick'), (5, 'bitmap'), (6, 'position')):
                pt = self.top(base - k)
                if pt and pt[1] == 6:
                    pid = pt[0].hex()
                    if name == 'tick' and off < 3:
                        tk = int.from_bytes(key, 'big'); tk = tk - (1 << 256) if tk >> 255 else tk
                        return (['tick.grossNet', 'tick.feeGrowthOutside0', 'tick.feeGrowthOutside1'][off], pid, tk)
                    if name == 'bitmap' and off == 0:
                        w = int.from_bytes(key, 'big'); w = w - (1 << 256) if w >> 255 else w
                        return ('bitmap', pid, w)
                    if name == 'position' and off < 3:
                        return (['position.liquidity', 'position.feeGrowthInsideLast0', 'position.feeGrowthInsideLast1'][off], pid, key.hex())
        return ('unresolved',)
