"""Second implementation for scripts/model.py: the repository's own FullMath compiled by solc 0.8.26 and run by forge,
and a Solidity copy of its text with one replaceable MULMOD word. Operands: recorded (a, b, denominator) triples of the
census, the directed operands of model_faults.py and random ones. For each triple the outputs of the library, of the
copy without a fault and of the copy with each (site, kind) are hashed into one digest per test contract; the test
passes when the digest computed in the EVM equals the one computed from model.py.
MFAULT=1 inverts one model output per contract on purpose: every test must then fail.
Usage: forgevec.py <n census triples> <seed> <c41.txt> [...]"""
import sys, os, json, random, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ncen, seed = int(sys.argv[1]), int(sys.argv[2])
FAULT = os.environ.get('MFAULT') == '1'
kp = subprocess.Popen([W + '/build/keccak256'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
def keccak(b):
    kp.stdin.write(b.hex() + '\n'); kp.stdin.flush(); return bytes.fromhex(kp.stdout.readline().strip())
M = model.M; rnd = random.Random(seed)
tri = set()
for fn in sys.argv[3:]:
    for ln in open(fn):
        if ln.startswith('R ') :
            f = ln.split()
            if f[2] == '22892': tri.add((int(f[10], 16), int(f[11], 16), int(f[14], 16)))
tri = sorted(tri); rnd.shuffle(tri); vec = tri[:ncen]
# directed: borrows, powers of two, prod1 == 1, denominators just above prod1
for _ in range(120):
    a1 = rnd.getrandbits(rnd.choice([128, 160, 200])) | 1; s_ = rnd.getrandbits(20) + 1
    b1 = (-s_ * pow(a1, -1, 1 << 256)) % (1 << 256); p1 = (a1 * b1) >> 256
    vec.append((a1, b1, min(M, p1 + 1 + rnd.getrandbits(rnd.choice([1, 8, 64])))))
    a2 = (rnd.getrandbits(40) | 1) << 200; b2 = (rnd.getrandbits(90) | 1) << 56
    vec.append((a2, b2, ((a2 * b2) >> 256) + 2 + (rnd.getrandbits(16) << rnd.choice([0, 1, 7, 64]))))
    vec.append((1 << 200, (1 << 56) + rnd.getrandbits(8), (1 << rnd.choice([1, 64, 96, 128])) * (rnd.getrandbits(8) | 1) + (2 if rnd.getrandbits(1) else 0)))
    vec.append((rnd.getrandbits(256), rnd.getrandbits(256), rnd.getrandbits(rnd.choice([64, 160, 256])) | 1))
    vec.append((rnd.getrandbits(128), rnd.getrandbits(128), rnd.getrandbits(100) + 1))
COMBOS = [(22892, k) for k in range(6)] + [(22921, k) for k in range(6)] + [(23678, k) for k in range(6)]
def outs(a, b, d):
    o = [model.mul_div(a, b, d), model.mul_div_up(a, b, d), model.mul_div(a, b, d), model.mul_div_up(a, b, d)]     # lib, libUp, copy(0), copyUp(0)
    for site, kind in COMBOS:
        o.append(model.mul_div(a, b, d, site, kind) if site != 23678 else model.mul_div(a, b, d))
        o.append(model.mul_div_up(a, b, d, site, kind))
    return o
os.system('rm -f %s/forge/test/T*.sol' % W)
per = 40; nfiles = 0; nout = 0
for i in range(0, len(vec), per):
    ch = vec[i:i + per]; h = b'\x00' * 32; first = True
    for a, b, d in ch:
        for st, val in outs(a, b, d):
            ok = st == 'ok'; v = val if ok else 0
            if FAULT and first: v ^= 1; first = False
            h = keccak(h + bytes([1 if ok else 0]) + v.to_bytes(32, 'big')); nout += 1
    data = ''.join('%064x%064x%064x' % t for t in ch)
    open('%s/forge/test/T%03d.sol' % (W, nfiles), 'w').write('''// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;
import {Harness} from "../src/Harness.sol";
contract T%03d {
    bytes constant V = hex"%s";
    function test_digest() external {
        Harness hs = new Harness();
        bytes memory v = V; bytes32 h;
        for (uint256 i = 0; i < %d; i++) {
            uint256 a; uint256 b; uint256 d;
            assembly { let p := add(add(v, 32), mul(i, 96)) a := mload(p) b := mload(add(p, 32)) d := mload(add(p, 64)) }
            h = one(h, hs, a, b, d);
        }
        require(h == 0x%s, "digest differs from the model");
    }
    function acc(bytes32 h, bool ok, uint256 val) internal pure returns (bytes32) { return keccak256(abi.encodePacked(h, ok, ok ? val : uint256(0))); }
    function one(bytes32 h, Harness hs, uint256 a, uint256 b, uint256 d) internal view returns (bytes32) {
        try hs.lib(a, b, d) returns (uint256 r) { h = acc(h, true, r); } catch { h = acc(h, false, 0); }
        try hs.libUp(a, b, d) returns (uint256 r) { h = acc(h, true, r); } catch { h = acc(h, false, 0); }
        try hs.copy(a, b, d, 0, 0) returns (uint256 r) { h = acc(h, true, r); } catch { h = acc(h, false, 0); }
        try hs.copyUp(a, b, d, 0, 0) returns (uint256 r) { h = acc(h, true, r); } catch { h = acc(h, false, 0); }
        for (uint256 s = 0; s < 3; s++) {
            uint256 site = s == 0 ? 22892 : (s == 1 ? 22921 : 23678);
            for (uint256 k = 0; k < 6; k++) {
                try hs.copy(a, b, d, site, k) returns (uint256 r) { h = acc(h, true, r); } catch { h = acc(h, false, 0); }
                try hs.copyUp(a, b, d, site, k) returns (uint256 r) { h = acc(h, true, r); } catch { h = acc(h, false, 0); }
            }
        }
        return h;
    }
}
''' % (nfiles, data, len(ch), h.hex()))
    nfiles += 1
json.dump({'triples': len(vec), 'fromCensus': min(ncen, len(tri)), 'directedAndRandom': len(vec) - min(ncen, len(tri)), 'testContracts': nfiles, 'outputsHashed': nout, 'seed': seed, 'fault': FAULT},
          open(W + '/out/forgevec%s.json' % ('-fault' if FAULT else ''), 'w'), indent=1)
print(open(W + '/out/forgevec%s.json' % ('-fault' if FAULT else '')).read())
