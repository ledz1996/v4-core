"""Run mpt.py against the Ethereum project's TrieTests and RLPTests (files in dl/, fetched from ethereum/tests develop)."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpt
def b(s):
    if s is None: return None
    return bytes.fromhex(s[2:]) if s.startswith("0x") else s.encode()
tot = bad = 0
for name, secure, ordered in (("trieanyorder.json", False, False), ("trieanyorder_secureTrie.json", True, False), ("hex_encoded_securetrie_test.json", True, False),
                              ("trietest.json", False, True), ("trietest_secureTrie.json", True, True)):
    d = json.load(open("dl/" + name))
    for tn, t in d.items():
        kv = {}
        items = t["in"] if ordered else list(t["in"].items())
        for k, v in items:
            k = b(k); v = b(v)
            if secure: k = mpt.keccak(k)
            if v is None or v == b"": kv.pop(k, None)   # deletion: final content is what counts for the root
            else: kv[k] = v
        got = "0x" + mpt.build_root(list(kv.items())).hex(); tot += 1
        if got != t["root"]: bad += 1; print("FAIL", name, tn, got, t["root"])
print("trie tests:", tot, "run,", bad, "failed")
d = json.load(open("dl/rlptest.json")); rt = rb = 0
def conv(x):
    if isinstance(x, list): return [conv(i) for i in x]
    if isinstance(x, int): return mpt.int_be(x)
    if isinstance(x, str):
        if x.startswith("#"): return mpt.int_be(int(x[1:]))
        return x.encode()
for tn, t in d.items():
    want = bytes.fromhex(t["out"][2:] if t["out"].startswith("0x") else t["out"]); val = conv(t["in"]); rt += 1
    if mpt.enc(val) != want or mpt.dec(want) != val: rb += 1; print("FAIL rlp", tn)
print("rlp tests:", rt, "run,", rb, "failed")
