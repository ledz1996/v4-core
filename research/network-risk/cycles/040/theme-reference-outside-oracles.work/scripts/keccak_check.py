"""Outside check of the fresh keccak sponge and of evm.py's keccak.
1. fresh sponge with domain 0x06 against hashlib.sha3_256 (OpenSSL) on random inputs of every length 0..600 and longer ones.
2. evm.py keccak against the fresh sponge with domain 0x01 on the same inputs.
3. the two published Keccak-256 values every Ethereum client carries: keccak('') and keccak(rlp('')) = empty trie root."""
import sys, os, random, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'build', 'shims')); sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '..', 'tools', 'opdiff'))
import freshkeccak, evm
seed = 4001; rnd = random.Random(seed); n1 = n2 = bad1 = bad2 = 0
lens = list(range(0, 601)) * 3 + [rnd.randrange(601, 5000) for _ in range(600)]
for L in lens:
    d = rnd.randbytes(L)
    n1 += 1; bad1 += freshkeccak.sha3_256(d) != hashlib.sha3_256(d).digest()
    n2 += 1; bad2 += evm.keccak(d) != freshkeccak.keccak256(d)
kv = {'': 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470', '80': '56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421'}
fixed = all(freshkeccak.keccak256(bytes.fromhex(k)).hex() == v and evm.keccak(bytes.fromhex(k)).hex() == v for k, v in kv.items())
out = {'seed': seed, 'sha3_256_vs_openssl': {'cases': n1, 'mismatch': bad1}, 'evm_keccak_vs_fresh': {'cases': n2, 'mismatch': bad2}, 'fixedVectors': fixed,
       'openssl': __import__('ssl').OPENSSL_VERSION}
print(json.dumps(out)); json.dump(out, open(os.path.join(HERE, '..', 'out', 'keccak-check.json'), 'w'), indent=1)
