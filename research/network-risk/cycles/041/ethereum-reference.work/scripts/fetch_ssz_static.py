"""Fetch ssz_static cases of consensus-spec-tests (master) for the containers the light client check hashes."""
import urllib.request, ssl, os, sys, json, hashlib
out = sys.argv[1]
B = "https://raw.githubusercontent.com/ethereum/consensus-spec-tests/master/tests/mainnet"
types = ["BeaconBlockHeader", "ExecutionPayloadHeader", "SyncCommittee", "SigningData", "ForkData", "LightClientHeader"]
got, miss = [], []
ctx = ssl.create_default_context()
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"user-agent": "curl/8"}), timeout=30, context=ctx) as r: return r.read()
    except Exception as e: return None
for fork in ["deneb", "electra", "fulu"]:
    for t in types:
        for suite, n in [("ssz_random", 5), ("ssz_zero", 1), ("ssz_max", 1), ("ssz_nil", 1), ("ssz_one", 1), ("ssz_lengthy", 1), ("ssz_random_chaos", 1)]:
            for c in range(n):
                p = f"{fork}/{t}/{suite}/case_{c}"
                r = get(f"{B}/{fork}/ssz_static/{t}/{suite}/case_{c}/roots.yaml")
                v = get(f"{B}/{fork}/ssz_static/{t}/{suite}/case_{c}/value.yaml") if r else None
                if r and v:
                    os.makedirs(os.path.join(out, p), exist_ok=True)
                    open(os.path.join(out, p, "roots.yaml"), "wb").write(r); open(os.path.join(out, p, "value.yaml"), "wb").write(v)
                    got.append({"case": p, "rootsSha256": hashlib.sha256(r).hexdigest(), "valueSha256": hashlib.sha256(v).hexdigest()})
                else: miss.append(p)
json.dump({"base": B, "got": got, "missing": miss}, open(os.path.join(out, "index.json"), "w"), indent=1)
print(len(got), "cases,", len(miss), "missing")
