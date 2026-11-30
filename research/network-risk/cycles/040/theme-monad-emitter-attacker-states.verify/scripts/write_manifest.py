#!/usr/bin/env python3
# Writes MANIFEST.json of the verify directory: per result the command, seed, endpoint with build string, block and hashes.
import os, json, hashlib
V = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def sha(p):
    h = hashlib.sha256()
    with open(os.path.join(V, p), 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
def hs(*ps): return {p: sha(p) for p in ps if os.path.exists(os.path.join(V, p))}
BLK = {'number': 126727302, 'hash': '0xf38c046f30592ee5152cfd28e25dd837bc5ce30ac354e9f7dc714a5f248ff22e', 'stateRoot': '0x1c78fae0b2b1037a4fc23e0174b649819990d6b5a0b715f7adc51e730988ee69',
       'receiptsRoot': '0xc0ad5ae8fd6e1590c14bea324af7a4d15573ffed7b95754c2797719ab810a141', 'sameOn': ['rpc.monad.xyz', 'rpc3.monad.xyz', 'rpc.ankr.com/monad_mainnet', 'monad.drpc.org']}
EP = {'https://rpc.monad.xyz': 'Monad/0.16.7', 'https://rpc1.monad.xyz': 'Monad/0.16.7', 'https://rpc-mainnet.monadinfra.com': 'Monad/0.16.7', 'https://rpc3.monad.xyz': 'Monad/unknown',
      'https://rpc.ankr.com/monad_mainnet': 'Monad/unknown', 'https://monad.drpc.org': 'Geth/v10.0.0/drpc (gateway string)', 'https://monad-mainnet.g.alchemy.com/v2/demo': 'Monad/unknown at the first call, no answer afterwards, not used',
      'http://127.0.0.1:18545': 'anvil/v1.5.1 (revm), local, no fork'}
scripts = sorted('scripts/' + os.path.relpath(os.path.join(r, f), os.path.join(V, 'scripts')) for r, _, fs in os.walk(os.path.join(V, 'scripts')) for f in fs)
M = {
 'unit': 'theme-monad-emitter-attacker-states', 'role': 'independent verifier', 'written': '2026-11-30', 'workDir': 'research/network-risk/cycles/040/theme-monad-emitter-attacker-states.verify',
 'replication': 'replication.json, written before any replication ran; sha256 ' + sha('replication.json'),
 'buildStrings': {'read': 'python3 scripts/rpc.py <provider> web3_clientVersion, at the start and at the end of the work', 'answers': EP,
                  'statement': 'Build unchanged, no rerun owed: the three endpoints that report a version report Monad/0.16.7, the string cycle 39 recorded.'},
 'block': BLK,
 'notes': [
  'Nothing outside this verify directory and the verdicts file was written. The researcher scripts were copied to rcopy/ and run from there; their directory was only read.',
  'Deviation from replication.json, R2: the run of the shipped library bytes on the processor (scripts/r2/nat.c) was refused by the permission system of this session before it ran. It was not retried and no other way to execute package bytes was tried. The fallback is the tagged source compiled with clang.',
  'Deviation from replication.json, R3: event topics and function selectors were computed with cast keccak and cast sig of Foundry 1.5.1; scripts/keccak.py (own code) is checked against cast on 13 inputs and is the hash used for storage slots, pool ids and the receipts trie.',
  'The brief says forge is not installed. /root/.foundry/bin holds forge, cast, anvil and chisel 1.5.1, placed at 09:24 UTC on 2026-11-30 by the session that owns this review (commit 13ca324). This verifier installed nothing and used cast (hashing only) and anvil (local, no fork).',
  'A second command that compiled the tagged source with gcc 13.3 through a two function shim for __builtin_addcll and __builtin_subcll was also refused; the gcc build was dropped. gcc 13.3 does not compile category/core/runtime/uint256/intrinsics.hpp of the tag without such a shim.',
  'Scenario faults of the verifier found and fixed before the recorded runs: a liquidity above the per tick cap (TickLiquidityOverflow), and a price limit of -1 that the ABI decoder of the PoolManager rejects.',
  'out/r2-cases.bin (114,983,763 bytes), out/r2-expected.bin and out/r2-got-srcnat_clang.bin were deleted after hashing to save disk; hashes are in out/r2-bin-sha256.txt and the generator reproduces the first two from the seed.',
  'eth_getProof is not served by rpc3.monad.xyz or Ankr (method not found) and is closed on the free dRPC plan, so tools/opdiff/anchor.py could not tie a storage word to a state root and its selftest was not run.'],
 'results': [
  {'id': 'package-identity', 'command': 'curl https://pkg.category.xyz/dists/noble/InRelease ; curl .../dists/noble/main/binary-amd64/Packages.gz ; curl https://pkg.category.xyz/keys/public-key.asc ; gpg --verify InRelease ; sha256sum cycles/027/theme-monad-package-read.work/dl/monad_0.16.7_amd64.deb ; ar p <deb> control.tar.gz | tar -xzO ./md5sums',
   'observed': 'Good signature by EdDSA subkey 08582828F5D1F9DBE42E29EE2DD2DB78C5EAED87 of primary 7C42CFAB84ABB23B5040082CDE2DABCA749E2B10 (the public part comes from the same host). InRelease lists Packages.gz sha256 7ad122d763fdab52adb9dea893ecf2edb10c68bd49a65c88395ad22d19e19357, equal to the file fetched. Packages.gz lists monad_0.16.7_amd64.deb sha256 3cb9dba5501b61ea3487bd042e2b8d12f871cff0e2e15409210e2cef0f8e81fb, equal to the local file. md5sums inside the deb lists libmonad_execution.so dafb8b779cf0face1882d04f821e82c3, equal to the cycle 27 extraction.'},
  {'id': 'R1-providers', 'command': 'cd scripts/goref && go build -o ../../out/goref . ; cd .. ; python3 poolstate.py ankr drpc ; python3 r1.py gas=150000000 <ankr|rpc3|infra|monadxyz|drpc>', 'seed': 40143,
   'endpoints': ['https://rpc.ankr.com/monad_mainnet', 'https://rpc3.monad.xyz', 'https://rpc-mainnet.monadinfra.com', 'https://rpc.monad.xyz', 'https://monad.drpc.org'], 'block': BLK['number'], 'blockHash': BLK['hash'],
   'files': hs('raw/pool3783_126727302.json', 'out/r1-ankr.json', 'out/r1-rpc3.json', 'out/r1-infra.json', 'out/r1-monadxyz.json', 'out/r1-drpc.json', 'out/goref')},
  {'id': 'R1-revm', 'command': 'anvil --port 18545 --hardfork cancun --gas-limit 3000000000 --code-size-limit 100000 --chain-id 143 ; python3 scripts/r1_revm.py', 'seed': 40143, 'endpoint': 'http://127.0.0.1:18545',
   'files': hs('raw/poolmanager_runtime_126727302.hex', 'out/r1-revm.json')},
  {'id': 'R1-planted-faults', 'command': 'python3 scripts/r1_faults.py ankr', 'files': hs('out/r1-faults-ankr.json')},
  {'id': 'R1-against-researcher', 'command': 'inline comparison of out/r1-<provider>.json with the researcher out/rpccheck.json, 24 cases', 'files': hs('out/r1-vs-researcher.json')},
  {'id': 'canary', 'command': 'python3 scripts/canary_check.py', 'block': BLK['number'], 'files': hs('out/canary-check.json')},
  {'id': 'R2-source-on-processor', 'command': 'curl https://raw.githubusercontent.com/category-labs/monad/v0.16.7/<path> for the ten headers of out/monad-v0.16.7-source-sha256.txt ; clang++ -std=c++23 -O3 -march=haswell -I<tree> -o out/srcnat_clang scripts/r2/srcnat.cpp ; cd scripts/r2/gen && go build -o ../../../out/r2gen . ; out/r2gen gen 40143 400000 out/r2-cases.bin out/r2-expected.bin ; out/srcnat_clang < out/r2-cases.bin > out/r2-got-srcnat_clang.bin ; out/r2gen cmp out/r2-cases.bin out/r2-expected.bin out/r2-got-srcnat_clang.bin',
   'seed': 40143, 'compiler': 'Ubuntu clang 18.1.3', 'processor': 'this machine, Intel Xeon with AVX2, BMI2, ADX', 'observed': '891,347 cases (udiv 325,218, umod 75,168, mulmod 270,809, addmod 70,489, sdiv 74,802, smod 74,861; 8,000 divisions and 131 modular products that need the add back step), 0 mismatches. Planted faults in a copy of uint256.hpp: quotient digit not decremented on add back gives 16,475 mismatches; estimate not corrected before the multiply aborts on an assertion.',
   'files': hs('out/r2-bin-sha256.txt', 'out/monad-v0.16.7-source-sha256.txt', 'out/srcnat_clang', 'out/r2gen')},
  {'id': 'R2-emitter-source', 'command': 'curl https://raw.githubusercontent.com/category-labs/monad/v0.16.7/category/vm/compiler/ir/x86/emitter.cpp ; read lines 3419-3475, 7373-7447, 7770-7865, 8166-8260', 'files': hs('out/monad-v0.16.7-source-sha256.txt')},
  {'id': 'R3-scan', 'command': 'python3 scripts/r3_scan.py <infra|rpc1|monadxyz> 125426597 126727302 out/r3-<provider>.json ; python3 scripts/r3_sample.py <ankr|rpc3> 14', 'seed': 40143,
   'endpoints': ['https://rpc-mainnet.monadinfra.com', 'https://rpc1.monad.xyz', 'https://rpc.monad.xyz', 'https://rpc.ankr.com/monad_mainnet', 'https://rpc3.monad.xyz'], 'blocks': '125426597 to 126727302',
   'files': hs('out/r3-infra.json', 'out/r3-rpc1.json', 'out/r3-monadxyz.json', 'out/r3-sample-ankr.json', 'out/r3-sample-rpc3.json')},
  {'id': 'R3-receipt-and-pool', 'command': 'python3 scripts/r3_receipts.py 126403509 0x0d7438ab1568e91273806caf55d9683c960f773ac76dbfcf467c5e4da13d9125 infra ankr rpc3 monadxyz ; inline read of pool 0xe61e6612 with scripts/poolstate.py on ankr and infra',
   'block': 126403509, 'blockHash': '0xc4b4076b01bf77fbb1be17ebbbadaafa6a5cab76db4fc89243b90e14fa3b2171', 'files': hs('out/r3-receipts-126403509.json', 'raw/poolE61e_126727302.json', 'raw/poolE61e_latest.json')},
  {'id': 'mined-exact-output', 'command': 'python3 scripts/r_exout_mined.py 0x229145af09b70169abb8d2bf6219b88325c395079934b86ead7ba9e2044adff5 infra infra ankr ; python3 scripts/r_exout_mined.py 0xb056e39f5a92aec7ae391e7c20b50f263fbdba954d588cf9934630dd2aa9b556 infra infra ankr 0x18a9fc874581f3ba12b7898f80a683c66fd5877fd74b26a85ba9a3a79c549954',
   'blocks': {'125560565': '0x8bf3962044265ab1241b17b05459537a9153875fa0a79d7c8eb9be75e423f790', '126626514': '0x61f1cc411f6da45e0a6bd22283e3080d3e4b87c333b59c87b5a6b0411f87e847'}, 'files': hs('out/r-exout-mined-0x229145af.json', 'out/r-exout-mined-0xb056e39f.json')},
  {'id': 'step3-planted-fault', 'command': 'cp -r <researcher>/scripts rcopy/ ; cp -r <researcher>/out/fn rcopy/out/ ; cp <researcher>/out/model/tables.json rcopy/out/model/ ; cp <researcher>/out/cov-siteB.txt rcopy/out/ ; cp <researcher>/raw/pm-runtime-143.hex <researcher>/raw/pool-3783-state.json rcopy/raw/ ; python3 -I scripts/plant.py 400 4900 borrow-limb0-dropped ; python3 -I scripts/plant.py 7000 4101 borrow-limb0-dropped ; python3 -I scripts/plant.py 400 4900 none directed ; python3 -I scripts/plant.py 400 4900 borrow-limb0-dropped directed ; python3 -I scripts/dump_streams.py 0x5810 0x5860 0x5a34',
   'seeds': [4900, 4101], 'files': hs('rcopy/out/model/mB-borrow-limb0-dropped-s4900.json', 'rcopy/out/model/mB-borrow-limb0-dropped-s4101.json', 'rcopy/out/model/mB-directed-s4900.json', 'rcopy/out/model/mB-borrow-limb0-dropped-directed-s4900.json', 'out/streams-dump.json', 'rcopy/scripts/mB.py', 'rcopy/scripts/mchain40.py', 'rcopy/raw/pm-runtime-143.hex')},
  {'id': 'step4-fresh-arithmetic', 'command': 'python3 -I scripts/xfresh.py 50000 40143', 'seed': 40143, 'files': hs('out/xfresh-s40143.json')},
 ],
 'scripts': {p: sha(p) for p in scripts},
}
json.dump(M, open(os.path.join(V, 'MANIFEST.json'), 'w'), indent=1)
print('results', len(M['results']), 'scripts', len(scripts))
